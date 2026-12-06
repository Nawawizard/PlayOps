#!/usr/bin/env python3
"""End-to-end smoke test for a running PlayOps deployment (stdlib only).

Modes
  default   read-only: health endpoint, SPA shell, login rejection of bad credentials.
            Safe against production.
  --full    also logs in, exercises tasks / inventory / audit and WRITES test data.
            Use only on CI or staging databases — never production.

Credentials come from flags or env (SMOKE_EMAIL / SMOKE_PASSWORD) and are never printed.
Exit code 0 = all checks passed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

FAILED: list[str] = []


def call(base: str, method: str, path: str, body: object | None = None, token: str | None = None,
         expect: tuple[int, ...] = (200, 201)) -> tuple[int, object]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    try:
        payload: object = json.loads(raw) if raw else None
    except ValueError:
        payload = raw.decode(errors="replace")[:200]
    if status not in expect:
        raise AssertionError(f"{method} {path} -> {status} (expected {expect}): {str(payload)[:300]}")
    return status, payload


def check(name: str, fn) -> object:
    try:
        out = fn()
        print(f"  ok   {name}")
        return out
    except Exception as exc:  # noqa: BLE001
        print(f"  FAIL {name}: {exc}")
        FAILED.append(name)
        return None


def wait_healthy(base: str, seconds: int) -> None:
    deadline = time.time() + seconds
    while True:
        try:
            call(base, "GET", "/api/health")
            return
        except Exception:
            if time.time() > deadline:
                raise
            time.sleep(3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="Public origin, e.g. https://staging.example.com")
    ap.add_argument("--email", default=os.environ.get("SMOKE_EMAIL"))
    ap.add_argument("--password", default=os.environ.get("SMOKE_PASSWORD"))
    ap.add_argument("--full", action="store_true", help="write test data (CI/staging only)")
    ap.add_argument("--wait", type=int, default=90, help="seconds to wait for /api/health")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    v1 = base + "/api/v1"
    print(f"Smoke test against {base} ({'full' if a.full else 'read-only'})")

    check("API health", lambda: wait_healthy(base, a.wait))

    def spa() -> None:
        with urllib.request.urlopen(base + "/tasks", timeout=20) as r:
            html = r.read().decode()
            assert r.status == 200 and "<div id=\"root\">" in html, "SPA shell not served for client route"

    check("PWA shell served (SPA fallback)", spa)
    check("manifest served", lambda: call(base, "GET", "/manifest.webmanifest"))
    check("bad credentials rejected", lambda: call(v1, "POST", "/auth/login",
                                                   {"email": "nobody@invalid.example", "password": "wrong-password"}, expect=(401,)))
    check("protected endpoint requires auth", lambda: call(v1, "GET", "/tasks", expect=(401,)))

    if not a.full:
        return report()
    if not (a.email and a.password):
        print("  FAIL --full needs --email/--password (or SMOKE_EMAIL/SMOKE_PASSWORD)")
        return 1

    tok: dict = check("login", lambda: call(v1, "POST", "/auth/login", {"email": a.email, "password": a.password})[1]) or {}
    t = tok.get("access_token")
    if not t:
        return report()
    me = call(v1, "GET", "/auth/me", token=t)[1]
    if isinstance(me, dict) and me.get("must_change_password"):
        new_pw = a.password + "-x"
        check("temporary password blocks API", lambda: call(v1, "GET", "/tasks", token=t, expect=(403,)))
        check("change temporary password", lambda: call(v1, "POST", "/auth/change-password",
                                                        {"current_password": a.password, "new_password": new_pw}, token=t))
        t = call(v1, "POST", "/auth/login", {"email": a.email, "password": new_pw})[1]["access_token"]  # type: ignore[index]

    tag = uuid.uuid4().hex[:6].upper()
    post = lambda p, b: call(v1, "POST", p, b, token=t)[1]  # noqa: E731
    zone = check("create zone", lambda: post("/master/zones", {"code": f"SZ{tag}", "name": f"Smoke Zone {tag}"}))
    unit = check("create unit", lambda: post("/master/units", {"code": f"U{tag}", "name": "pcs"}))
    loc = check("create storage location", lambda: post("/master/storage-locations",
                                                        {"code": f"L{tag}", "name": f"Gudang {tag}", "zone_id": zone["id"]}))
    item = check("create item", lambda: post("/inventory/items", {"sku": f"SKU{tag}", "name": f"Baut {tag}",
                                                                 "unit_id": unit["id"], "min_stock": "2"}))
    check("goods receipt posts stock", lambda: post("/inventory/transactions", {
        "txn_type": "in", "reference": "smoke", "lines": [{"item_id": item["id"], "quantity": "10", "to_location_id": loc["id"]}]}))
    check("goods issue posts stock", lambda: post("/inventory/transactions", {
        "txn_type": "out", "reference": "smoke", "lines": [{"item_id": item["id"], "quantity": "3", "from_location_id": loc["id"]}]}))

    def balance() -> None:
        rows = call(v1, "GET", f"/inventory/balances?item_id={item['id']}", token=t)[1]
        total = sum(float(r["quantity"]) for r in rows)  # type: ignore[union-attr]
        assert abs(total - 7) < 1e-9, f"expected balance 7, got {total}"

    check("balance = 10 - 3", balance)
    check("over-issue is refused", lambda: call(v1, "POST", "/inventory/transactions", {
        "txn_type": "out", "lines": [{"item_id": item["id"], "quantity": "100", "from_location_id": loc["id"]}]}, token=t, expect=(400, 409, 422)))
    task = check("create task", lambda: post("/tasks", {"title": f"Smoke task {tag}"}))

    def audited() -> None:
        logs = call(v1, "GET", f"/audit-logs?entity_type=tasks&entity_id={task['id']}", token=t)[1]
        assert logs["total"] >= 1, "task creation not audited"  # type: ignore[index]

    check("task creation is audited", audited)
    check("dashboard", lambda: call(v1, "GET", "/dashboard/manager", token=t))
    check("report json", lambda: call(v1, "GET", "/reports/inventory?format=json", token=t))
    return report()


def report() -> int:
    if FAILED:
        print(f"\n{len(FAILED)} check(s) failed: {', '.join(FAILED)}")
        return 1
    print("\nAll smoke checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
