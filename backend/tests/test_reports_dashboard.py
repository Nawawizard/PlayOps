from datetime import UTC, datetime, timedelta

from app.services.scheduler import run_jobs


def test_dashboards(client, f):
    m = f.user("manager")
    z = f.zone()
    s = f.user("staff", zones=[z])
    hm, hs = f.headers(m), f.headers(s)
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    client.post("/api/v1/tasks", headers=hm, json={"title": "Telat", "due_at": past, "zone_id": str(z.id),
                                                    "assignee_ids": [str(s.id)]})
    d = client.get("/api/v1/dashboard/manager", headers=hm)
    assert d.status_code == 200, d.text
    body = d.json()
    assert body["kpi"]["overdue_tasks"] >= 1
    zone = next(x for x in body["zones"] if x["id"] == str(z.id))
    assert zone["overdue_tasks"] == 1
    assert client.get("/api/v1/dashboard/manager", headers=hs).status_code == 403
    sd = client.get("/api/v1/dashboard/staff", headers=hs).json()
    assert sd["kpi"]["overdue"] == 1 and sd["my_tasks"][0]["title"] == "Telat"


def test_reports_and_exports(client, f):
    m = f.user("manager")
    hm = f.headers(m)
    client.post("/api/v1/tasks", headers=hm, json={"title": "X", "assignee_ids": [str(m.id)]})
    for name in ("events", "budget", "inventory", "tasks", "operations", "maintenance", "employee-activity"):
        r = client.get(f"/api/v1/reports/{name}", headers=hm)
        assert r.status_code == 200, (name, r.text)
        assert "columns" in r.json()
        x = client.get(f"/api/v1/reports/{name}?format=xlsx", headers=hm)
        assert x.status_code == 200 and x.content[:2] == b"PK"
        p = client.get(f"/api/v1/reports/{name}?format=pdf", headers=hm)
        assert p.status_code == 200 and p.content[:4] == b"%PDF"
    tl = f.user("team_leader")
    ht = f.headers(tl)
    assert client.get("/api/v1/reports/tasks", headers=ht).status_code == 200
    assert client.get("/api/v1/reports/tasks?format=xlsx", headers=ht).status_code == 403  # no export permission
    assert client.get("/api/v1/reports/tasks", headers=f.headers(f.user("staff"))).status_code == 403


def test_scheduler_deadline_reminders(client, f, db):
    m = f.user("manager")
    s = f.user("staff")
    soon = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    client.post("/api/v1/tasks", headers=f.headers(m), json={"title": "Segera", "due_at": soon, "assignee_ids": [str(s.id)]})
    stats = run_jobs(db)
    assert stats["deadline"] >= 1
    again = run_jobs(db)
    assert again.get("deadline", 0) == 0  # de-duplicated


def test_audit_viewer_and_activity(client, f):
    m = f.user("manager")
    hm = f.headers(m)
    client.post("/api/v1/master/units", headers=hm, json={"code": "BOX", "name": "Box"})
    r = client.get(f"/api/v1/audit-logs?actor_user_id={m.id}", headers=hm).json()
    assert r["total"] >= 1 and r["items"][0]["actor_name"] == m.full_name
    assert client.get("/api/v1/audit-logs", headers=f.headers(f.user("staff"))).status_code == 403
    assert client.get("/api/v1/audit-logs/activity-summary", headers=hm).status_code == 200
