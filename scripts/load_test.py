#!/usr/bin/env python3
"""Small concurrent load test (stdlib only) for staging / local stacks — never production.

Simulates N concurrent users hitting the read-heavy endpoints staff use all day
(dashboard, task list, notifications, inventory) for a fixed duration and reports
throughput and latency percentiles. Credentials: --email/--password or SMOKE_EMAIL/SMOKE_PASSWORD.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import threading
import time
import urllib.error
import urllib.request

PATHS = ["/dashboard/manager", "/dashboard/staff", "/tasks?page=1&size=25", "/notifications/unread-count",
         "/inventory/items?page=1&size=25", "/events?page=1&size=25", "/maintenance/tickets?open_only=true"]


def login(base: str, email: str, password: str) -> str:
    req = urllib.request.Request(base + "/api/v1/auth/login", method="POST",
                                 data=json.dumps({"email": email, "password": password}).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())["access_token"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--email", default=os.environ.get("SMOKE_EMAIL"))
    ap.add_argument("--password", default=os.environ.get("SMOKE_PASSWORD"))
    ap.add_argument("--users", type=int, default=50)
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--p95-budget-ms", type=float, default=500)
    a = ap.parse_args()
    base = a.base.rstrip("/")
    token = login(base, a.email, a.password)
    lat: list[float] = []
    errors: list[str] = []
    lock = threading.Lock()
    stop = time.time() + a.seconds

    def worker(i: int) -> None:
        n = i
        while time.time() < stop:
            path = PATHS[n % len(PATHS)]
            n += 1
            req = urllib.request.Request(base + "/api/v1" + path, headers={"Authorization": f"Bearer {token}"})
            t0 = time.perf_counter()
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    r.read()
                ok = True
            except urllib.error.HTTPError as e:
                ok = False
                err = f"{e.code} {path}"
            except Exception as e:  # noqa: BLE001
                ok = False
                err = f"{type(e).__name__} {path}"
            dt = (time.perf_counter() - t0) * 1000
            with lock:
                lat.append(dt)
                if not ok:
                    errors.append(err)
            time.sleep(0.2)  # think time between clicks

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(a.users)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    lat.sort()
    p = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))]  # noqa: E731
    print(f"users={a.users} duration={a.seconds}s requests={len(lat)} rps={len(lat) / a.seconds:.1f} "
          f"errors={len(errors)}")
    print(f"latency ms: p50={p(0.5):.0f} p95={p(0.95):.0f} p99={p(0.99):.0f} max={lat[-1]:.0f} mean={statistics.mean(lat):.0f}")
    if errors:
        print("sample errors:", errors[:5])
    return 0 if not errors and p(0.95) <= a.p95_budget_ms else 1


if __name__ == "__main__":
    raise SystemExit(main())
