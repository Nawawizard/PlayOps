import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.models.master import StorageLocation, Unit


@pytest.fixture
def setup(f, db):
    unit = Unit(id=uuid.uuid4(), code=f"U{uuid.uuid4().hex[:4]}", name="pcs")
    l1 = StorageLocation(id=uuid.uuid4(), code=f"L{uuid.uuid4().hex[:4]}", name="Gudang A")
    l2 = StorageLocation(id=uuid.uuid4(), code=f"L{uuid.uuid4().hex[:4]}", name="Gudang B")
    db.add_all([unit, l1, l2])
    db.flush()
    mgr = f.user("manager")
    inv_staff = f.user("inventory_staff")
    return {"unit": unit, "l1": l1, "l2": l2, "mgr": mgr, "inv": inv_staff}


def _item(client, h, unit, sku="BAL-1", min_stock=5):
    r = client.post("/api/v1/inventory/items", headers=h, json={"sku": sku, "name": f"Balon {sku}",
                                                                 "unit_id": str(unit.id), "min_stock": min_stock})
    assert r.status_code == 201, r.text
    return r.json()


def test_stock_flow(client, f, db, setup):
    h = f.headers(setup["inv"])
    item = _item(client, h, setup["unit"])
    l1, l2 = setup["l1"], setup["l2"]
    r = client.post("/api/v1/inventory/transactions", headers=h, json={"txn_type": "in", "lines": [
        {"item_id": item["id"], "quantity": 10, "to_location_id": str(l1.id)}]})
    assert r.status_code == 201 and r.json()["status"] == "posted", r.text
    r = client.post("/api/v1/inventory/transactions", headers=h, json={"txn_type": "transfer", "lines": [
        {"item_id": item["id"], "quantity": 4, "from_location_id": str(l1.id), "to_location_id": str(l2.id)}]})
    assert r.status_code == 201
    bal = {b["location_name"]: float(b["quantity"]) for b in client.get(
        f"/api/v1/inventory/balances?item_id={item['id']}", headers=h).json()}
    assert bal == {"Gudang A": 6.0, "Gudang B": 4.0}
    # cannot issue more than available
    r = client.post("/api/v1/inventory/transactions", headers=h, json={"txn_type": "out", "lines": [
        {"item_id": item["id"], "quantity": 7, "from_location_id": str(l1.id)}]})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "insufficient_stock"
    it = client.get(f"/api/v1/inventory/items/{item['id']}", headers=h).json()
    assert float(it["on_hand"]) == 10 and it["is_low"] is False
    mv = client.get(f"/api/v1/inventory/movements?item_id={item['id']}", headers=h).json()
    assert mv["total"] == 3


def test_balance_cannot_be_changed_directly(db, client, f, setup):
    h = f.headers(setup["inv"])
    item = _item(client, h, setup["unit"], sku="DIRECT")
    client.post("/api/v1/inventory/transactions", headers=h, json={"txn_type": "in", "lines": [
        {"item_id": item["id"], "quantity": 3, "to_location_id": str(setup["l1"].id)}]})
    with pytest.raises(DBAPIError), db.begin_nested():
        db.execute(text("UPDATE stock_balances SET quantity = 999 WHERE item_id = :i"), {"i": item["id"]})


def test_adjustment_requires_approval(client, f, setup):
    hi = f.headers(setup["inv"])
    hm = f.headers(setup["mgr"])
    item = _item(client, hi, setup["unit"], sku="ADJ1")
    l1 = setup["l1"]
    r = client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "adjustment", "lines": [
        {"item_id": item["id"], "quantity": 5, "to_location_id": str(l1.id)}]})
    assert r.status_code == 400  # reason required
    r = client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "adjustment", "reason": "Temuan",
                                                                         "lines": [{"item_id": item["id"], "quantity": 5,
                                                                                    "to_location_id": str(l1.id)}]})
    assert r.json()["status"] == "pending_approval"
    assert float(client.get(f"/api/v1/inventory/items/{item['id']}", headers=hi).json()["on_hand"]) == 0
    appr = client.get("/api/v1/approvals?status=pending", headers=hm).json()["items"]
    req = next(a for a in appr if a["entity_id"] == r.json()["id"])
    # inventory staff cannot approve
    assert client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hi, json={"approve": True}).status_code == 403
    d = client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hm, json={"approve": True, "note": "OK"})
    assert d.status_code == 200 and d.json()["status"] == "approved"
    assert float(client.get(f"/api/v1/inventory/items/{item['id']}", headers=hi).json()["on_hand"]) == 5


def test_rejection_requires_note_and_leaves_stock_untouched(client, f, setup):
    hi, hm = f.headers(setup["inv"]), f.headers(setup["mgr"])
    item = _item(client, hi, setup["unit"], sku="ADJ2")
    r = client.post("/api/v1/inventory/transactions", headers=hi, json={
        "txn_type": "adjustment", "reason": "Salah hitung",
        "lines": [{"item_id": item["id"], "quantity": 3, "to_location_id": str(setup["l1"].id)}]}).json()
    req = next(a for a in client.get("/api/v1/approvals?status=pending", headers=hm).json()["items"] if a["entity_id"] == r["id"])
    no_note = client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hm, json={"approve": False})
    assert no_note.status_code == 400 and no_note.json()["detail"]["code"] == "note_required"
    d = client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hm, json={"approve": False, "note": "Tidak ada bukti"})
    assert d.status_code == 200 and d.json()["status"] == "rejected"
    assert client.get(f"/api/v1/inventory/transactions/{r['id']}", headers=hi).json()["status"] == "rejected"
    assert float(client.get(f"/api/v1/inventory/items/{item['id']}", headers=hi).json()["on_hand"]) == 0


def test_stock_opname(client, f, setup):
    hi, hm = f.headers(setup["inv"]), f.headers(setup["mgr"])
    item = _item(client, hi, setup["unit"], sku="OPN1")
    l1 = setup["l1"]
    client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "in", "lines": [
        {"item_id": item["id"], "quantity": 10, "to_location_id": str(l1.id)}]})
    op = client.post("/api/v1/inventory/opnames", headers=hi, json={"location_id": str(l1.id)}).json()
    line = op["lines"][0]
    client.put(f"/api/v1/inventory/opnames/{op['id']}/counts", headers=hi,
               json=[{"line_id": line["id"], "counted_qty": 8}])
    client.post(f"/api/v1/inventory/opnames/{op['id']}/submit", headers=hi)
    req = next(a for a in client.get("/api/v1/approvals?status=pending", headers=hm).json()["items"]
               if a["entity_id"] == op["id"])
    assert client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hm, json={"approve": True}).status_code == 200
    assert float(client.get(f"/api/v1/inventory/items/{item['id']}", headers=hi).json()["on_hand"]) == 8


def test_event_workflow_with_reservation(client, f, setup, db):
    hm, hi = f.headers(setup["mgr"]), f.headers(setup["inv"])
    l1 = setup["l1"]
    item = _item(client, hi, setup["unit"], sku="EVT1")
    client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "in", "lines": [
        {"item_id": item["id"], "quantity": 20, "to_location_id": str(l1.id)}]})
    evs = f.user("event_staff")
    he = f.headers(evs)
    start = datetime.now(UTC) + timedelta(days=7)
    r = client.post("/api/v1/events", headers=he, json={"name": "Festival Balon", "start_at": start.isoformat(),
                                                         "end_at": (start + timedelta(hours=5)).isoformat()})
    assert r.status_code == 201, r.text
    ev = r.json()
    assert ev["status"] == "draft" and ev["pic_user_id"] == str(evs.id)
    # event staff needs approval for draft -> planned
    r = client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": "planned"})
    assert r.json()["result"] == "pending_approval"
    req = next(a for a in client.get("/api/v1/approvals?status=pending", headers=hm).json()["items"]
               if a["entity_id"] == ev["id"])
    client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hm, json={"approve": True})
    assert client.get(f"/api/v1/events/{ev['id']}", headers=he).json()["status"] == "planned"
    # illegal jump
    assert client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": "ongoing"}).status_code == 400
    client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": "preparation"})
    reqs = client.post(f"/api/v1/events/{ev['id']}/requirements", headers=he,
                       json={"item_id": item["id"], "quantity": 15}).json()
    client.post(f"/api/v1/events/{ev['id']}/checklist", headers=he, json={"title": "Sound system"})
    # not ready: checklist open + not reserved
    r = client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": "ready"})
    assert r.status_code == 400 and r.json()["detail"]["code"] == "not_ready"
    r = client.post(f"/api/v1/events/{ev['id']}/requirements/{reqs[0]['id']}/reserve", headers=he,
                    json={"location_id": str(l1.id), "quantity": 25})
    assert r.status_code == 400
    r = client.post(f"/api/v1/events/{ev['id']}/requirements/{reqs[0]['id']}/reserve", headers=he,
                    json={"location_id": str(l1.id), "quantity": 15})
    assert float(r.json()[0]["reserved"]) == 15
    # reserved stock cannot be issued to others
    r = client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "out", "lines": [
        {"item_id": item["id"], "quantity": 6, "from_location_id": str(l1.id)}]})
    assert r.status_code == 400
    # but can be issued to the event, consuming the reservation
    r = client.post("/api/v1/inventory/transactions", headers=hi, json={"txn_type": "out", "event_id": ev["id"], "lines": [
        {"item_id": item["id"], "quantity": 15, "from_location_id": str(l1.id)}]})
    assert r.status_code == 201, r.text
    cl = client.get(f"/api/v1/events/{ev['id']}/checklist", headers=he).json()
    client.patch(f"/api/v1/events/{ev['id']}/checklist/{cl[0]['id']}", headers=he, json={"is_done": True})
    for st in ("ready", "ongoing", "completed"):
        r = client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": st})
        assert r.status_code == 200, r.text
    r = client.put(f"/api/v1/events/{ev['id']}/evaluation", headers=he, json={"rating": 4, "summary": "Lancar"})
    assert r.status_code == 200
    # budget submit after completion not allowed; history recorded
    hist = client.get(f"/api/v1/events/{ev['id']}/history", headers=he).json()
    assert [h["to_status"] for h in hist] == ["draft", "planned", "preparation", "ready", "ongoing", "completed"]


def test_event_budget_approval_and_cancel(client, f):
    m = f.user("manager")
    evs = f.user("event_staff")
    he, hm = f.headers(evs), f.headers(m)
    start = datetime.now(UTC) + timedelta(days=3)
    ev = client.post("/api/v1/events", headers=he, json={"name": "Lomba", "start_at": start.isoformat(),
                                                          "end_at": (start + timedelta(hours=2)).isoformat()}).json()
    b = client.post(f"/api/v1/events/{ev['id']}/budget", headers=he,
                    json={"category": "Hadiah", "description": "Piala", "planned_amount": 500000}).json()
    assert float(b["total_planned"]) == 500000
    b = client.post(f"/api/v1/events/{ev['id']}/budget/submit", headers=he).json()
    assert b["pending_approval"]
    req = next(a for a in client.get("/api/v1/approvals?status=pending", headers=hm).json()["items"]
               if a["request_type"] == "event_budget")
    client.post(f"/api/v1/approvals/{req['id']}/decide", headers=hm, json={"approve": True})
    assert client.get(f"/api/v1/events/{ev['id']}/budget", headers=he).json()["approved"]
    # changing the planned amount resets approval
    item_id = b["items"][0]["id"]
    b = client.put(f"/api/v1/events/{ev['id']}/budget/{item_id}", headers=he,
                   json={"category": "Hadiah", "description": "Piala", "planned_amount": 750000}).json()
    assert b["approved"] is False
    assert client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": "cancelled"}).status_code == 400
    r = client.post(f"/api/v1/events/{ev['id']}/transition", headers=he, json={"to_status": "cancelled", "note": "Hujan"})
    assert r.status_code == 200 and r.json()["event"]["cancel_reason"] == "Hujan"
    # other staff cannot manage
    other = f.user("staff")
    assert client.patch(f"/api/v1/events/{ev['id']}", headers=f.headers(other), json={"name": "x"}).status_code == 403
