"""Rules added to align with PlayOps Master System Blueprint v1.0 (see docs/BLUEPRINT_GAP_ANALYSIS.md)."""
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.models.audit import AuditLog
from app.models.common import Notification
from app.models.event import Event
from app.models.master import StatusDefinition


def _status(db, code):
    return db.execute(select(StatusDefinition).where(StatusDefinition.module == "task",
                                                     StatusDefinition.code == code)).scalar_one()


def test_task_review_flow(client, f, db):
    dept = f.department()
    lead = f.user("supervisor", department=dept)
    worker = f.user("staff", department=dept)
    hl, hw = f.headers(lead), f.headers(worker)
    t = client.post("/api/v1/tasks", headers=hl, json={"title": "Pasang banner", "assignee_ids": [str(worker.id)],
                                                        "requires_review": True}).json()
    assert t["requires_review"] is True and t["status"]["code"] == "open"
    completed, review, progress = _status(db, "completed"), _status(db, "in_review"), _status(db, "in_progress")
    # the assignee cannot skip review
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=hw, json={"status_id": str(completed.id)})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "review_required"
    assert client.post(f"/api/v1/tasks/{t['id']}/status", headers=hw,
                       json={"status_id": str(review.id), "note": "Sudah dipasang"}).status_code == 200
    # ...nor approve their own work
    assert client.post(f"/api/v1/tasks/{t['id']}/status", headers=hw,
                       json={"status_id": str(completed.id)}).status_code == 403
    # sending back requires a note
    assert client.post(f"/api/v1/tasks/{t['id']}/status", headers=hl,
                       json={"status_id": str(progress.id)}).status_code == 400
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=hl,
                    json={"status_id": str(progress.id), "note": "Posisi miring"})
    assert r.status_code == 200 and r.json()["status"]["code"] == "in_progress"
    client.post(f"/api/v1/tasks/{t['id']}/status", headers=hw, json={"status_id": str(review.id)})
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=hl, json={"status_id": str(completed.id), "note": "OK"})
    assert r.status_code == 200 and r.json()["completed_at"] is not None


def test_task_watchers_can_see_and_are_notified(client, f, db):
    lead = f.user("supervisor", department=f.department())
    watcher = f.user("staff")  # other department, would normally not see the task
    stranger = f.user("staff")
    hl = f.headers(lead)
    t = client.post("/api/v1/tasks", headers=hl, json={"title": "Rapat vendor", "watcher_ids": [str(watcher.id)]}).json()
    assert [w["id"] for w in t["watchers"]] == [str(watcher.id)]
    assert db.execute(select(Notification).where(Notification.user_id == watcher.id,
                                                 Notification.type == "task_shared")).first()
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=f.headers(watcher)).status_code == 200
    assert client.get("/api/v1/tasks", headers=f.headers(watcher)).json()["total"] == 1
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=f.headers(stranger)).status_code == 404
    # a watcher can read but not change status
    done = _status(db, "completed")
    assert client.post(f"/api/v1/tasks/{t['id']}/status", headers=f.headers(watcher),
                       json={"status_id": str(done.id)}).status_code == 403
    # unshare
    r = client.put(f"/api/v1/tasks/{t['id']}/watchers", headers=hl, json={"watcher_ids": []})
    assert r.status_code == 200 and r.json()["watchers"] == []
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=f.headers(watcher)).status_code == 404


def test_operational_report_department_and_issue_to_task(client, f, db):
    dept = f.department()
    z = f.zone()
    tl = f.user("team_leader", zones=[z], department=dept)
    staff = f.user("staff", zones=[z])
    r = client.post("/api/v1/operations/reports", headers=f.headers(staff), json={
        "report_date": str(date.today()), "zone_id": str(z.id), "department_id": str(dept.id),
        "summary": "Ramai", "follow_up_required": True,
        "issues": [{"description": "Lampu jalur mati", "severity": "medium", "follow_up_user_id": str(tl.id),
                    "follow_up_action": "Ganti lampu"}]})
    assert r.status_code == 201, r.text
    rep = r.json()
    assert rep["department_id"] == str(dept.id) and rep["follow_up_required"] is True
    issue = rep["issues"][0]
    # staff lacks task.create
    assert client.post(f"/api/v1/operations/issues/{issue['id']}/task", headers=f.headers(staff), json={}).status_code == 403
    r = client.post(f"/api/v1/operations/issues/{issue['id']}/task", headers=f.headers(tl), json={})
    assert r.status_code == 200, r.text
    assert r.json()["task_id"] and r.json()["status"] == "in_progress"
    task = client.get(f"/api/v1/tasks/{r.json()['task_id']}", headers=f.headers(tl)).json()
    assert task["description"] == "Ganti lampu" and [a["id"] for a in task["assignees"]] == [str(tl.id)]
    assert client.post(f"/api/v1/operations/issues/{issue['id']}/task", headers=f.headers(tl), json={}).status_code == 400


def test_event_review_then_archive(client, f, db):
    mgr = f.user("manager")
    ev_staff = f.user("event_staff")
    he, hm = f.headers(ev_staff), f.headers(mgr)
    start = datetime.now(UTC) + timedelta(days=3)
    ev = client.post("/api/v1/events", headers=he, json={"name": "Pentas Seni", "start_at": start.isoformat(),
                                                         "end_at": (start + timedelta(hours=4)).isoformat(),
                                                         "pic_user_id": str(ev_staff.id)}).json()
    assert client.post(f"/api/v1/events/{ev['id']}/review", headers=hm, json={"note": "Bagus"}).status_code == 400
    assert client.post(f"/api/v1/events/{ev['id']}/archive", headers=hm).status_code == 400
    db.get(Event, uuid.UUID(ev["id"])).status = "completed"
    db.flush()
    # event staff has no event.approve
    assert client.post(f"/api/v1/events/{ev['id']}/review", headers=he, json={"note": "x"}).status_code == 403
    r = client.post(f"/api/v1/events/{ev['id']}/archive", headers=he)
    assert r.status_code == 400 and r.json()["detail"]["code"] == "review_required"
    r = client.post(f"/api/v1/events/{ev['id']}/review", headers=hm, json={"note": "Pengunjung melebihi target"})
    assert r.status_code == 200 and r.json()["reviewed_by"] == str(mgr.id)
    assert client.post(f"/api/v1/events/{ev['id']}/archive", headers=he).json()["archived_at"]
    ids = [e["id"] for e in client.get("/api/v1/events", headers=hm).json()["items"]]
    assert ev["id"] not in ids
    ids = [e["id"] for e in client.get("/api/v1/events?archived=true", headers=hm).json()["items"]]
    assert ev["id"] in ids
    # archived events are read-only until restored
    assert client.patch(f"/api/v1/events/{ev['id']}", headers=he, json={"venue": "Aula"}).status_code == 400
    assert client.post(f"/api/v1/events/{ev['id']}/unarchive", headers=he).json()["archived_at"] is None


def test_asset_condition_and_custodian(client, f):
    inv = f.user("inventory_staff")
    tech = f.user("maintenance_staff")
    hi = f.headers(inv)
    body = {"asset_tag": f"AST-{uuid.uuid4().hex[:5]}", "name": "Genset", "condition": "fair",
            "custodian_user_id": str(tech.id)}
    r = client.post("/api/v1/inventory/assets", headers=hi, json=body)
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["condition"] == "fair" and a["custodian_name"] == tech.full_name
    assert client.post("/api/v1/inventory/assets", headers=hi, json={**body, "asset_tag": "X1", "condition": "rusak"}
                       ).status_code == 422
    lst = client.get(f"/api/v1/inventory/assets?custodian_user_id={tech.id}", headers=hi).json()
    assert [x["id"] for x in lst["items"]] == [a["id"]]


def test_request_id_is_returned_and_audited(client, f, db):
    m = f.user("manager")
    r = client.post("/api/v1/tasks", headers={**f.headers(m), "X-Request-ID": "req-test-12345"}, json={"title": "Korelasi"})
    assert r.headers["x-request-id"] == "req-test-12345"
    row = db.execute(select(AuditLog).where(AuditLog.entity_id == r.json()["id"])).scalars().first()
    assert row is not None and row.request_id == "req-test-12345"
    # malformed ids are replaced, never echoed back
    r = client.get("/api/v1/auth/me", headers={**f.headers(m), "X-Request-ID": "bad id<script>"})
    assert r.headers["x-request-id"] != "bad id<script>" and len(r.headers["x-request-id"]) == 32
