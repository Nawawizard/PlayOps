import uuid
from datetime import date, timedelta

from app.models.inventory import Asset
from app.models.master import StorageLocation, Unit


def test_operational_report_flow(client, f, db):
    z1, z2 = f.zone(), f.zone()
    tl = f.user("team_leader", zones=[z1])
    staff = f.user("staff", zones=[z1])
    hs, ht = f.headers(staff), f.headers(tl)
    # cannot report for a zone not assigned
    r = client.post("/api/v1/operations/reports", headers=hs, json={"report_date": str(date.today()),
                                                                    "zone_id": str(z2.id), "summary": "x"})
    assert r.status_code == 403
    r = client.post("/api/v1/operations/reports", headers=hs, json={
        "report_date": str(date.today()), "zone_id": str(z1.id), "summary": "Ramai", "visitor_count": 300,
        "condition": "minor_issue", "issues": [{"description": "Antrian panjang", "severity": "medium"}]})
    assert r.status_code == 201, r.text
    rep = r.json()
    dup = client.post("/api/v1/operations/reports", headers=hs, json={"report_date": str(date.today()),
                                                                      "zone_id": str(z1.id), "summary": "dup"})
    assert dup.status_code == 409
    assert client.post(f"/api/v1/operations/reports/{rep['id']}/review", headers=ht, json={}).status_code == 400
    assert client.post(f"/api/v1/operations/reports/{rep['id']}/submit", headers=hs).json()["status"] == "submitted"
    assert client.patch(f"/api/v1/operations/reports/{rep['id']}", headers=hs, json={"summary": "x"}).status_code == 400
    # team leader of the zone sees and reviews it
    assert client.get("/api/v1/operations/reports", headers=ht).json()["total"] == 1
    r = client.post(f"/api/v1/operations/reports/{rep['id']}/review", headers=ht, json={"note": "Tambah petugas"})
    assert r.json()["status"] == "reviewed"
    # other zone staff can't see
    other = f.user("staff", zones=[z2])
    assert client.get(f"/api/v1/operations/reports/{rep['id']}", headers=f.headers(other)).status_code == 404
    # escalate issue to maintenance
    issue = rep["issues"][0]
    t = client.post(f"/api/v1/operations/issues/{issue['id']}/escalate", headers=hs)
    assert t.status_code == 200, t.text
    assert t.json()["code"].startswith("MNT-")


def test_maintenance_ticket_to_work_order_with_materials(client, f, db):
    unit = Unit(id=uuid.uuid4(), code=f"U{uuid.uuid4().hex[:4]}", name="pcs")
    loc = StorageLocation(id=uuid.uuid4(), code=f"L{uuid.uuid4().hex[:4]}", name="Gudang Teknik")
    db.add_all([unit, loc])
    db.flush()
    asset = Asset(id=uuid.uuid4(), asset_tag=f"AST-{uuid.uuid4().hex[:4]}", name="Komidi Putar", status="operational")
    db.add(asset)
    db.flush()
    mgr, tech, staff, invs = f.user("manager"), f.user("maintenance_staff"), f.user("staff"), f.user("inventory_staff")
    hm, ht, hs, hi = f.headers(mgr), f.headers(tech), f.headers(staff), f.headers(invs)
    item = client.post("/api/v1/inventory/items", headers=hi, json={"sku": "BOLT", "name": "Baut", "unit_id": str(unit.id)}).json()
    client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "in", "lines": [
        {"item_id": item["id"], "quantity": 50, "to_location_id": str(loc.id)}]})
    r = client.post("/api/v1/maintenance/tickets", headers=hs, json={
        "title": "Bunyi aneh", "description": "Gearbox berisik", "asset_id": str(asset.id), "severity": "high",
        "asset_out_of_service": True})
    assert r.status_code == 201, r.text
    tk = r.json()
    db.refresh(asset)
    assert asset.status == "broken"
    # reporter sees own ticket, other staff does not
    assert client.get(f"/api/v1/maintenance/tickets/{tk['id']}", headers=hs).status_code == 200
    assert client.get(f"/api/v1/maintenance/tickets/{tk['id']}", headers=f.headers(f.user("staff"))).status_code == 404
    # staff can't assign
    assert client.post(f"/api/v1/maintenance/tickets/{tk['id']}/assign", headers=hs,
                       json={"technician_id": str(tech.id)}).status_code == 403
    r = client.post(f"/api/v1/maintenance/tickets/{tk['id']}/assign", headers=hm, json={"technician_id": str(tech.id)})
    assert r.json()["status"] == "assigned"
    wo = client.post("/api/v1/maintenance/work-orders", headers=hm, json={
        "title": "Ganti baut gearbox", "ticket_id": tk["id"], "technician_id": str(tech.id)}).json()
    assert wo["asset_id"] == str(asset.id)
    r = client.post(f"/api/v1/maintenance/work-orders/{wo['id']}/materials", headers=ht, json={
        "item_id": item["id"], "location_id": str(loc.id), "quantity": 8})
    assert r.status_code == 201, r.text
    assert client.post(f"/api/v1/maintenance/work-orders/{wo['id']}/start", headers=ht).json()["status"] == "in_progress"
    assert client.get(f"/api/v1/maintenance/tickets/{tk['id']}", headers=hm).json()["status"] == "in_progress"
    r = client.post(f"/api/v1/maintenance/work-orders/{wo['id']}/complete", headers=ht,
                    json={"actions_taken": "Baut diganti", "labor_hours": 2})
    assert r.status_code == 200, r.text
    assert r.json()["materials"][0]["stock_transaction_id"] is not None
    assert float(client.get(f"/api/v1/inventory/items/{item['id']}", headers=hi).json()["on_hand"]) == 42
    r = client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=ht,
                    json={"to_status": "resolved"})
    assert r.status_code == 400  # resolution required
    r = client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=ht,
                    json={"to_status": "resolved", "resolution": "Gearbox normal"})
    assert r.json()["status"] == "resolved"
    db.refresh(asset)
    assert asset.status == "maintenance"  # back in service only after verification
    # the technician cannot verify their own repair
    assert client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=ht,
                       json={"to_status": "verified"}).status_code == 403
    # sending back for rework needs a note
    assert client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=hm,
                       json={"to_status": "in_progress"}).status_code == 400
    r = client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=hm,
                    json={"to_status": "in_progress", "note": "Masih bunyi"})
    assert r.json()["status"] == "in_progress" and r.json()["resolved_at"] is None
    client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=ht,
                json={"to_status": "resolved", "resolution": "Bearing diganti"})
    assert client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=hm,
                       json={"to_status": "closed"}).status_code == 400  # must be verified first
    r = client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=hm, json={"to_status": "verified"})
    assert r.status_code == 200, r.text
    assert r.json()["verified_by"] == str(mgr.id) and r.json()["verifier_name"]
    db.refresh(asset)
    assert asset.status == "operational"
    assert client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=ht,
                       json={"to_status": "closed"}).status_code == 403
    assert client.post(f"/api/v1/maintenance/tickets/{tk['id']}/transition", headers=hm,
                       json={"to_status": "closed"}).json()["status"] == "closed"
    hist = client.get(f"/api/v1/maintenance/assets/{asset.id}/history", headers=hm).json()
    assert len(hist["tickets"]) == 1 and len(hist["work_orders"]) == 1


def test_preventive_schedule(client, f, db):
    asset = Asset(id=uuid.uuid4(), asset_tag=f"AST-{uuid.uuid4().hex[:4]}", name="Bianglala", status="operational")
    db.add(asset)
    db.flush()
    mgr, tech = f.user("manager"), f.user("maintenance_staff")
    hm, ht = f.headers(mgr), f.headers(tech)
    s = client.post("/api/v1/maintenance/schedules", headers=hm, json={
        "title": "Pelumasan", "asset_id": str(asset.id), "frequency_days": 30,
        "next_due_date": str(date.today()), "technician_id": str(tech.id)}).json()
    wo = client.post(f"/api/v1/maintenance/schedules/{s['id']}/generate", headers=hm).json()
    assert wo["wo_type"] == "preventive"
    assert client.post(f"/api/v1/maintenance/schedules/{s['id']}/generate", headers=hm).status_code == 400
    assert client.get("/api/v1/maintenance/work-orders?mine=true", headers=ht).json()["total"] == 1
    client.post(f"/api/v1/maintenance/work-orders/{wo['id']}/complete", headers=ht, json={"actions_taken": "Dilumasi"})
    sch = client.get("/api/v1/maintenance/schedules", headers=hm).json()
    sch = next(x for x in sch if x["id"] == s["id"])
    assert sch["next_due_date"] == str(date.today() + timedelta(days=30))
