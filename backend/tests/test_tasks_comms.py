from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.common import Notification
from app.models.master import StatusDefinition


def _status(db, code):
    return db.execute(select(StatusDefinition).where(StatusDefinition.module == "task",
                                                     StatusDefinition.code == code)).scalar_one()


def test_task_lifecycle_and_visibility(client, f, db):
    dept = f.department()
    lead = f.user("supervisor", department=dept)
    a = f.user("staff", department=dept)
    b = f.user("staff", department=dept)
    outsider = f.user("staff")
    h = f.headers(lead)
    due = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    r = client.post("/api/v1/tasks", headers=h, json={"title": "Cek wahana", "assignee_ids": [str(a.id), str(b.id)],
                                                       "due_at": due, "checklist": ["Rem", "Sabuk"]})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["code"].startswith("TSK-")
    assert t["department_id"] == str(dept.id)
    assert len(t["checklist"]) == 2
    # assignees notified
    assert db.execute(select(Notification).where(Notification.user_id == a.id, Notification.type == "task_assigned")).first()
    # visibility: assignee sees, outsider doesn't
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=f.headers(a)).status_code == 200
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=f.headers(outsider)).status_code == 404
    assert client.get("/api/v1/tasks", headers=f.headers(outsider)).json()["total"] == 0
    assert client.get("/api/v1/tasks?mine=true", headers=f.headers(a)).json()["total"] == 1
    # staff cannot create tasks
    assert client.post("/api/v1/tasks", headers=f.headers(a), json={"title": "x"}).status_code == 403
    # assignee cannot edit details but can change status + checklist
    ha = f.headers(a)
    assert client.patch(f"/api/v1/tasks/{t['id']}", headers=ha, json={"title": "hack"}).status_code == 403
    item = t["checklist"][0]["id"]
    r = client.patch(f"/api/v1/tasks/{t['id']}/checklist/{item}", headers=ha, json={"is_done": True})
    assert r.status_code == 200 and r.json()["is_done"]
    assert client.get(f"/api/v1/tasks/{t['id']}", headers=ha).json()["progress"] == 50
    done = _status(db, "completed")
    r = client.post(f"/api/v1/tasks/{t['id']}/status", headers=ha, json={"status_id": str(done.id), "note": "Beres"})
    assert r.status_code == 200
    assert r.json()["completed_at"] is not None and r.json()["progress"] == 100
    hist = client.get(f"/api/v1/tasks/{t['id']}/history", headers=h).json()
    assert [x["note"] for x in hist] == ["Dibuat", "Beres"]
    assert hist[1]["changed_by_name"] == a.full_name


def test_overdue_filter(client, f):
    m = f.user("manager")
    h = f.headers(m)
    past = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    client.post("/api/v1/tasks", headers=h, json={"title": "Lewat", "due_at": past})
    r = client.get("/api/v1/tasks?overdue=true", headers=h).json()
    assert r["total"] >= 1 and all(i["is_overdue"] for i in r["items"])


def test_comments_and_attachments(client, f):
    m = f.user("manager")
    s = f.user("staff")
    h = f.headers(m)
    t = client.post("/api/v1/tasks", headers=h, json={"title": "Diskusi", "assignee_ids": [str(s.id)]}).json()
    r = client.post("/api/v1/comments", headers=f.headers(s), json={"entity_type": "task", "entity_id": t["id"], "body": "Siap"})
    assert r.status_code == 201
    lst = client.get(f"/api/v1/comments?entity_type=task&entity_id={t['id']}", headers=h).json()
    assert lst[0]["author_name"] == s.full_name
    other = f.user("staff")
    assert client.get(f"/api/v1/comments?entity_type=task&entity_id={t['id']}", headers=f.headers(other)).status_code == 404
    r = client.post("/api/v1/attachments", headers=h, data={"entity_type": "task", "entity_id": t["id"]},
                    files={"file": ("foto.png", b"\x89PNG fake", "image/png")})
    assert r.status_code == 201, r.text
    att = r.json()
    d = client.get(f"/api/v1/attachments/{att['id']}/download", headers=f.headers(s))
    assert d.status_code == 200 and d.content == b"\x89PNG fake"
    bad = client.post("/api/v1/attachments", headers=h, data={"entity_type": "task", "entity_id": t["id"]},
                      files={"file": ("x.exe", b"MZ", "application/x-msdownload")})
    assert bad.status_code == 400


def test_announcements_audience_and_notifications(client, f, db):
    m = f.user("manager")
    d1, d2 = f.department(), f.department()
    u1, u2 = f.user("staff", department=d1), f.user("staff", department=d2)
    h = f.headers(m)
    r = client.post("/api/v1/announcements", headers=h, json={"title": "Briefing", "body": "Jam 8",
                                                               "audience": "department", "department_id": str(d1.id)})
    assert r.status_code == 201
    assert client.get("/api/v1/announcements", headers=f.headers(u1)).json()["total"] == 1
    assert client.get("/api/v1/announcements", headers=f.headers(u2)).json()["total"] == 0
    assert client.get("/api/v1/notifications/unread-count", headers=f.headers(u1)).json()["count"] == 1
    assert client.get("/api/v1/notifications/unread-count", headers=f.headers(u2)).json()["count"] == 0
    assert client.post("/api/v1/announcements", headers=f.headers(u1), json={"title": "x", "body": "y"}).status_code == 403
    client.post("/api/v1/notifications/read-all", headers=f.headers(u1))
    assert client.get("/api/v1/notifications/unread-count", headers=f.headers(u1)).json()["count"] == 0
