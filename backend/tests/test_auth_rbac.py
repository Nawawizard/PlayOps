from sqlalchemy import select, text

from app.models.audit import AuditLog


def test_health(client):
    assert client.get("/api/health").json()["status"] == "ok"


def test_login_refresh_logout_flow(client, f):
    u = f.user("staff", password="secret-pass-1")
    r = client.post("/api/v1/auth/login", json={"email": u.email, "password": "secret-pass-1"})
    assert r.status_code == 200, r.text
    tok = r.json()
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok['access_token']}"})
    assert me.status_code == 200
    assert me.json()["email"] == u.email
    assert "task.read" in me.json()["permissions"]
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": tok["refresh_token"]})
    assert r2.status_code == 200
    # old refresh token is rotated out
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tok["refresh_token"]}).status_code == 401
    # old access token's session was revoked by rotation
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok['access_token']}"}).status_code == 401
    new = r2.json()
    h = {"Authorization": f"Bearer {new['access_token']}"}
    assert client.post("/api/v1/auth/logout", json={"refresh_token": new["refresh_token"]}, headers=h).status_code == 200
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401


def test_wrong_password_and_lockout(client, f, db):
    u = f.user("staff", password="secret-pass-1")
    for _ in range(5):
        assert client.post("/api/v1/auth/login", json={"email": u.email, "password": "nope"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": u.email, "password": "secret-pass-1"})
    assert r.status_code == 423
    fails = db.execute(select(AuditLog).where(AuditLog.entity_id == str(u.id), AuditLog.action == "login_failed")).all()
    assert len(fails) == 5


def test_inactive_user_cannot_login(client, f):
    u = f.user("staff", password="secret-pass-1")
    u.status = "inactive"
    r = client.post("/api/v1/auth/login", json={"email": u.email, "password": "secret-pass-1"})
    assert r.status_code == 403


def test_unauthenticated_rejected(client):
    assert client.get("/api/v1/users").status_code == 401


def test_staff_cannot_manage_users_or_master(client, f):
    s = f.user("staff")
    h = f.headers(s)
    assert client.get("/api/v1/users", headers=h).status_code == 403
    assert client.post("/api/v1/master/zones", json={"code": "X", "name": "X"}, headers=h).status_code == 403
    # but lookup for pickers is allowed
    assert client.get("/api/v1/users/lookup", headers=h).status_code == 200


def test_manager_creates_user_with_audit_identity(client, f, db):
    m = f.user("manager")
    h = f.headers(m)
    dept = f.department()
    staff_role = f.role("staff")
    r = client.post("/api/v1/users", headers=h, json={
        "employee_code": "EMP-900", "full_name": "Budi", "email": "budi@x.id", "department_id": str(dept.id),
        "role_id": str(staff_role.id), "password": "initial-pass-1", "created_by": "00000000-0000-0000-0000-000000000000"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["created_by"] == str(m.id)  # client-supplied created_by is ignored
    log = db.execute(select(AuditLog).where(AuditLog.entity_type == "users", AuditLog.entity_id == body["id"],
                                            AuditLog.action == "create")).scalar_one()
    assert log.actor_user_id == m.id
    assert "password_hash" not in log.after_json


def test_supervisor_cannot_grant_manager_role(client, f):
    sup = f.user("supervisor")
    # supervisor has no users.manage by default -> 403
    r = client.post("/api/v1/users", headers=f.headers(sup), json={
        "employee_code": "E1", "full_name": "x", "email": "x@x.id", "role_id": str(f.role("manager").id),
        "password": "initial-pass-1"})
    assert r.status_code == 403


def test_update_records_before_after_with_reason(client, f, db):
    m = f.user("manager")
    h = f.headers(m) | {"X-Change-Reason": "Koreksi%20nama"}
    z = f.zone("Zona Air")
    r = client.put(f"/api/v1/master/zones/{z.id}", headers=h,
                   json={"code": z.code, "name": "Zona Air Baru", "is_active": True})
    assert r.status_code == 200, r.text
    log = db.execute(select(AuditLog).where(AuditLog.entity_id == str(z.id), AuditLog.action == "update")).scalar_one()
    assert log.before_json["name"] == "Zona Air"
    assert log.after_json["name"] == "Zona Air Baru"
    assert log.reason == "Koreksi nama"
    assert log.actor_user_id == m.id


def test_audit_log_is_append_only(db, f):
    f.user("staff")
    db.flush()
    row = db.execute(select(AuditLog).limit(1)).scalar_one()
    import pytest
    from sqlalchemy.exc import DBAPIError
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(text("UPDATE audit_logs SET action='x' WHERE id=:i"), {"i": row.id})
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(text("DELETE FROM audit_logs WHERE id=:i"), {"i": row.id})


def test_role_permission_management(client, f):
    m = f.user("manager")
    h = f.headers(m)
    r = client.post("/api/v1/roles", headers=h, json={"code": "cashier", "name": "Kasir", "data_scope": "own",
                                                       "permission_codes": ["task.read"]})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    r = client.patch(f"/api/v1/roles/{rid}", headers=h, json={"permission_codes": ["task.read", "event.read"]})
    assert sorted(p["code"] for p in r.json()["permissions"]) == ["event.read", "task.read"]
    assert client.patch(f"/api/v1/roles/{rid}", headers=h, json={"permission_codes": ["bogus"]}).status_code == 400
    mgr_role = f.role("manager")
    assert client.patch(f"/api/v1/roles/{mgr_role.id}", headers=h, json={"permission_codes": []}).status_code == 400


def test_deactivate_user_revokes_sessions(client, f):
    m = f.user("manager")
    s = f.user("staff")
    hs = f.headers(s)
    assert client.get("/api/v1/auth/me", headers=hs).status_code == 200
    r = client.post(f"/api/v1/users/{s.id}/status", headers=f.headers(m), json={"status": "inactive", "reason": "Resign"})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me", headers=hs).status_code == 401


def test_master_data_crud_and_system_status_protection(client, f):
    m = f.user("manager")
    h = f.headers(m)
    r = client.post("/api/v1/master/units", headers=h, json={"code": "PCS", "name": "Pieces"})
    assert r.status_code == 201
    assert client.post("/api/v1/master/units", headers=h, json={"code": "PCS", "name": "Dup"}).status_code == 409
    statuses = client.get("/api/v1/master/statuses", headers=h).json()
    ev = next(s for s in statuses if s["module"] == "event" and s["code"] == "draft")
    assert client.delete(f"/api/v1/master/statuses/{ev['id']}", headers=h).status_code == 400
    upd = {**{k: ev[k] for k in ("module", "code", "category", "color", "sort_order", "is_default", "is_active")},
           "name": "Konsep"}
    assert client.put(f"/api/v1/master/statuses/{ev['id']}", headers=h, json=upd).status_code == 200
    upd["code"] = "zzz"
    assert client.put(f"/api/v1/master/statuses/{ev['id']}", headers=h, json=upd).status_code == 400
    r = client.post("/api/v1/master/statuses", headers=h, json={"module": "task", "code": "review", "name": "Review",
                                                                 "category": "in_progress"})
    assert r.status_code == 201


def test_cors_origins_env_parsing(monkeypatch):
    from app.core.config import Settings

    monkeypatch.setenv("PLAYOPS_CORS_ORIGINS", "http://a.test, http://b.test")
    assert Settings().cors_origins == ["http://a.test", "http://b.test"]
    monkeypatch.setenv("PLAYOPS_CORS_ORIGINS", '["http://c.test"]')
    assert Settings().cors_origins == ["http://c.test"]


def test_temporary_password_only_unlocks_password_change(client, f):
    u = f.user("supervisor", password="temp-pass-123")
    u.must_change_password = True
    h = f.headers(u)
    blocked = client.get("/api/v1/tasks", headers=h)
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "password_change_required"
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200
    r = client.post("/api/v1/auth/change-password", headers=h,
                    json={"current_password": "temp-pass-123", "new_password": "brand-new-pass-456"})
    assert r.status_code == 200, r.text
    assert client.get("/api/v1/tasks", headers=h).status_code == 200
