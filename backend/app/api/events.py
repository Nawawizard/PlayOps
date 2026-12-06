import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.models.event import (
    Event,
    EventBudgetItem,
    EventChecklistItem,
    EventEvaluation,
    EventInventoryRequirement,
    EventStatusHistory,
    EventTeamMember,
)
from app.models.inventory import Item, StockReservation, StockTransaction, StockTransactionLine
from app.models.master import StorageLocation
from app.models.org import User
from app.schemas.common import Msg, Page
from app.schemas.event import (
    BudgetItemIn,
    BudgetItemOut,
    BudgetOut,
    ChecklistIn,
    ChecklistOut,
    ChecklistUpdate,
    EvaluationIn,
    EvaluationOut,
    EventIn,
    EventOut,
    EventReviewIn,
    EventStatusHistoryOut,
    EventUpdate,
    RequirementIn,
    RequirementOut,
    ReservationOut,
    ReserveIn,
    TeamMemberIn,
    TeamMemberOut,
    TransitionIn,
)
from app.services import access, approvals
from app.services import events as svc
from app.services import inventory as inv
from app.services.notifications import notify
from app.services.numbering import next_code

router = APIRouter(prefix="/events", tags=["events"])
FINAL = ("completed", "cancelled")


def out(db: Session, user: User, ev: Event) -> EventOut:
    pend = svc.pending(db, ev, "event_plan")
    return EventOut.model_validate(ev).model_copy(update={
        "can_manage": access.can_manage_event(db, user, ev),
        "pending_approval": "event_plan" if pend else None})


def _manageable(db: Session, user: User, event_id: uuid.UUID, allow_final: bool = False) -> Event:
    ev = access.get_event(db, user, event_id)
    if not access.can_manage_event(db, user, ev):
        raise forbidden("Anda tidak dapat mengelola event ini")
    if ev.archived_at is not None:
        raise bad_request("Event sudah diarsipkan; buka arsip terlebih dahulu")
    if not allow_final and ev.status in FINAL:
        raise bad_request("Event sudah selesai/dibatalkan dan tidak dapat diubah")
    return ev


@router.get("", response_model=Page[EventOut])
def list_events(
    q: str | None = None, status: str | None = None, event_type_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None, date_from: datetime | None = None, date_to: datetime | None = None,
    mine: bool = False, upcoming: bool = False, archived: bool = False, params: PageParams = Depends(),
    user: User = Depends(require("event.read")), db: Session = Depends(get_db),
) -> dict:
    stmt = select(Event).where(Event.archived_at.is_not(None) if archived else Event.archived_at.is_(None))
    if q:
        stmt = stmt.where(or_(Event.name.ilike(f"%{q}%"), Event.code.ilike(f"%{q}%")))
    if status:
        stmt = stmt.where(Event.status.in_(status.split(",")))
    if event_type_id:
        stmt = stmt.where(Event.event_type_id == event_type_id)
    if zone_id:
        stmt = stmt.where(Event.zone_id == zone_id)
    if date_from:
        stmt = stmt.where(Event.end_at >= date_from)
    if date_to:
        stmt = stmt.where(Event.start_at <= date_to)
    if upcoming:
        stmt = stmt.where(Event.end_at >= datetime.now(UTC), Event.status.not_in(FINAL))
    if mine:
        team = select(EventTeamMember.event_id).where(EventTeamMember.user_id == user.id)
        stmt = stmt.where(or_(Event.id.in_(team), Event.pic_user_id == user.id, Event.created_by == user.id))
    stmt = stmt.order_by(Event.start_at.asc() if upcoming else Event.start_at.desc())
    return paginate(db, stmt, params, transform=lambda e: out(db, user, e))


@router.post("", response_model=EventOut, status_code=201)
def create_event(body: EventIn, user: User = Depends(require("event.create")), db: Session = Depends(get_db)) -> EventOut:
    data = body.model_dump()
    data["pic_user_id"] = data["pic_user_id"] or user.id
    data["department_id"] = data["department_id"] or user.department_id
    ev = Event(id=uuid.uuid4(), code=next_code(db, "EVT"), status="draft", **data)
    db.add(ev)
    db.flush()
    db.add(EventTeamMember(id=uuid.uuid4(), event_id=ev.id, user_id=ev.pic_user_id, role_in_event="PIC"))
    db.add(EventStatusHistory(id=uuid.uuid4(), event_id=ev.id, from_status=None, to_status="draft",
                              changed_by=user.id, changed_at=datetime.now(UTC), note="Dibuat"))
    if ev.pic_user_id != user.id:
        notify(db, [ev.pic_user_id], "event_assigned", f"Anda menjadi PIC event {ev.name}", link=f"/events/{ev.id}",
               entity_type="event", entity_id=ev.id)
    db.commit()
    return out(db, user, ev)


@router.get("/{event_id}", response_model=EventOut)
def get_event(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> EventOut:
    return out(db, user, access.get_event(db, user, event_id))


@router.patch("/{event_id}", response_model=EventOut)
def update_event(event_id: uuid.UUID, body: EventUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> EventOut:
    ev = _manageable(db, user, event_id)
    data = body.model_dump(exclude_unset=True)
    old = (ev.start_at, ev.end_at)
    for k, v in data.items():
        if k in ("start_at", "end_at") and v is None:
            continue
        setattr(ev, k, v)
    if ev.end_at < ev.start_at:
        raise bad_request("Tanggal selesai harus setelah tanggal mulai")
    if (ev.start_at, ev.end_at) != old:
        notify(db, svc.team_ids(db, ev), "event_schedule_changed", f"Perubahan jadwal event {ev.name}",
               body=f"{ev.start_at:%d %b %Y %H:%M} – {ev.end_at:%d %b %Y %H:%M}", link=f"/events/{ev.id}",
               entity_type="event", entity_id=ev.id, exclude=user.id)
    db.commit()
    return out(db, user, ev)


@router.post("/{event_id}/transition")
def transition(event_id: uuid.UUID, body: TransitionIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> dict:
    ev = _manageable(db, user, event_id)
    result = svc.transition(db, ev, body.to_status, body.note, can_approve="event.approve" in user.permission_codes)
    db.commit()
    return {"result": result, "event": out(db, user, ev)}


@router.post("/{event_id}/review", response_model=EventOut)
def review_event(event_id: uuid.UUID, body: EventReviewIn, user: User = Depends(require("event.approve")),
                 db: Session = Depends(get_db)) -> EventOut:
    """Blueprint §5.5: a manager reviews a finished event (evaluation note) before it is archived."""
    ev = access.get_event(db, user, event_id)
    if ev.status != "completed":
        raise bad_request("Hanya event yang sudah selesai yang dapat direview")
    if ev.pic_user_id == user.id:
        raise forbidden("PIC tidak dapat mereview event yang ia pimpin")
    ev.reviewed_by, ev.reviewed_at, ev.review_note = user.id, datetime.now(UTC), body.note
    notify(db, svc.team_ids(db, ev), "event_reviewed", f"Event {ev.name} telah direview", body=body.note[:200],
           link=f"/events/{ev.id}", entity_type="event", entity_id=ev.id, exclude=user.id)
    db.commit()
    return out(db, user, ev)


@router.post("/{event_id}/archive", response_model=EventOut)
def archive_event(event_id: uuid.UUID, user: User = Depends(require("event.manage")),
                  db: Session = Depends(get_db)) -> EventOut:
    ev = access.get_event(db, user, event_id)
    if not access.can_manage_event(db, user, ev):
        raise forbidden()
    if ev.status not in FINAL:
        raise bad_request("Hanya event yang selesai atau dibatalkan yang dapat diarsipkan")
    if ev.status == "completed" and ev.reviewed_at is None:
        raise bad_request("Event yang selesai harus direview sebelum diarsipkan", "review_required")
    if ev.archived_at is not None:
        raise bad_request("Event sudah diarsipkan")
    ev.archived_at = datetime.now(UTC)
    db.commit()
    return out(db, user, ev)


@router.post("/{event_id}/unarchive", response_model=EventOut)
def unarchive_event(event_id: uuid.UUID, user: User = Depends(require("event.manage")),
                    db: Session = Depends(get_db)) -> EventOut:
    ev = access.get_event(db, user, event_id)
    if not access.can_manage_event(db, user, ev):
        raise forbidden()
    if ev.archived_at is None:
        raise bad_request("Event tidak dalam arsip")
    ev.archived_at = None
    db.commit()
    return out(db, user, ev)


@router.get("/{event_id}/history", response_model=list[EventStatusHistoryOut])
def history(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    access.get_event(db, user, event_id)
    rows = db.execute(select(EventStatusHistory, User.full_name).outerjoin(User, User.id == EventStatusHistory.changed_by)
                      .where(EventStatusHistory.event_id == event_id).order_by(EventStatusHistory.changed_at)).all()
    return [EventStatusHistoryOut.model_validate(h).model_copy(update={"changed_by_name": n}) for h, n in rows]


# ---- team --------------------------------------------------------------------------

@router.get("/{event_id}/team", response_model=list[TeamMemberOut])
def team(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    access.get_event(db, user, event_id)
    return list(db.execute(select(EventTeamMember).where(EventTeamMember.event_id == event_id)).scalars())


@router.post("/{event_id}/team", response_model=TeamMemberOut, status_code=201)
def add_member(event_id: uuid.UUID, body: TeamMemberIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> EventTeamMember:
    ev = _manageable(db, user, event_id)
    target = db.get(User, body.user_id)
    if target is None or target.status != "active":
        raise bad_request("Karyawan tidak valid")
    m = EventTeamMember(id=uuid.uuid4(), event_id=ev.id, user_id=body.user_id, role_in_event=body.role_in_event)
    db.add(m)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Karyawan sudah ada di tim event") from exc
    notify(db, [body.user_id], "event_assigned", f"Anda ditambahkan ke tim event {ev.name}",
           body=f"Peran: {body.role_in_event}", link=f"/events/{ev.id}", entity_type="event", entity_id=ev.id,
           exclude=user.id)
    db.commit()
    db.refresh(m)
    return m


@router.delete("/{event_id}/team/{member_id}", response_model=Msg)
def remove_member(event_id: uuid.UUID, member_id: uuid.UUID, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> Msg:
    ev = _manageable(db, user, event_id)
    m = db.get(EventTeamMember, member_id)
    if m is None or m.event_id != ev.id:
        raise not_found("Anggota tim")
    if m.user_id == ev.pic_user_id:
        raise bad_request("PIC tidak dapat dihapus dari tim; ganti PIC terlebih dahulu")
    db.delete(m)
    db.commit()
    return Msg(message="Anggota dihapus")


# ---- budget ---------------------------------------------------------------------------

def _budget(db: Session, ev: Event) -> BudgetOut:
    items = list(db.execute(select(EventBudgetItem).where(EventBudgetItem.event_id == ev.id)
                            .order_by(EventBudgetItem.category, EventBudgetItem.created_at)).scalars())
    return BudgetOut(items=[BudgetItemOut.model_validate(i) for i in items],
                     total_planned=sum((i.planned_amount for i in items), Decimal(0)),
                     total_actual=sum((i.actual_amount for i in items), Decimal(0)),
                     approved=ev.budget_approved, pending_approval=svc.pending(db, ev, "event_budget") is not None)


@router.get("/{event_id}/budget", response_model=BudgetOut)
def get_budget(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> BudgetOut:
    return _budget(db, access.get_event(db, user, event_id))


def _budget_changed(ev: Event, planned_changed: bool) -> None:
    if planned_changed and ev.budget_approved:
        ev.budget_approved = False  # planned budget changed -> needs re-approval


@router.post("/{event_id}/budget", response_model=BudgetOut, status_code=201)
def add_budget(event_id: uuid.UUID, body: BudgetItemIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> BudgetOut:
    ev = _manageable(db, user, event_id)
    db.add(EventBudgetItem(id=uuid.uuid4(), event_id=ev.id, **body.model_dump()))
    _budget_changed(ev, True)
    db.commit()
    return _budget(db, ev)


@router.put("/{event_id}/budget/{item_id}", response_model=BudgetOut)
def update_budget(event_id: uuid.UUID, item_id: uuid.UUID, body: BudgetItemIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> BudgetOut:
    ev = _manageable(db, user, event_id, allow_final=True)
    it = db.get(EventBudgetItem, item_id)
    if it is None or it.event_id != ev.id:
        raise not_found("Item anggaran")
    if ev.status in FINAL and body.planned_amount != it.planned_amount:
        raise bad_request("Anggaran rencana tidak dapat diubah setelah event selesai")
    planned_changed = body.planned_amount != it.planned_amount
    for k, v in body.model_dump().items():
        setattr(it, k, v)
    _budget_changed(ev, planned_changed)
    db.commit()
    return _budget(db, ev)


@router.delete("/{event_id}/budget/{item_id}", response_model=BudgetOut)
def delete_budget(event_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> BudgetOut:
    ev = _manageable(db, user, event_id)
    it = db.get(EventBudgetItem, item_id)
    if it is None or it.event_id != ev.id:
        raise not_found("Item anggaran")
    db.delete(it)
    _budget_changed(ev, True)
    db.commit()
    return _budget(db, ev)


@router.post("/{event_id}/budget/submit", response_model=BudgetOut)
def submit_budget(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> BudgetOut:
    ev = _manageable(db, user, event_id)
    b = _budget(db, ev)
    if not b.items:
        raise bad_request("Anggaran masih kosong")
    if b.approved or b.pending_approval:
        raise bad_request("Anggaran sudah disetujui atau sedang menunggu approval")
    approvals.create_request(db, "event_budget", "events", ev.id, f"Anggaran event {ev.code} — {ev.name}",
                             payload={"total_planned": str(b.total_planned), "items": len(b.items)},
                             department_id=ev.department_id)
    db.commit()
    return _budget(db, ev)


# ---- inventory requirements & reservations ---------------------------------------------

def _requirements(db: Session, ev: Event) -> list[RequirementOut]:
    rows = list(db.execute(select(EventInventoryRequirement).where(EventInventoryRequirement.event_id == ev.id)
                           .order_by(EventInventoryRequirement.created_at)).scalars())
    result = []
    for r in rows:
        item = db.get(Item, r.item_id)
        res = list(db.execute(select(StockReservation).where(StockReservation.event_id == ev.id,
                                                             StockReservation.item_id == r.item_id)
                              .order_by(StockReservation.created_at)).scalars())
        issued = db.execute(select(func.coalesce(func.sum(StockTransactionLine.quantity), 0))
                            .join(StockTransaction).where(StockTransaction.event_id == ev.id,
                                                          StockTransaction.txn_type == "out",
                                                          StockTransaction.status == "posted",
                                                          StockTransactionLine.item_id == r.item_id)).scalar_one()
        locs = db.execute(select(StorageLocation.id)).scalars().all()
        avail = sum((inv.available(db, r.item_id, loc) for loc in locs), Decimal(0))
        result.append(RequirementOut(
            id=r.id, item_id=r.item_id, item_name=item.name, item_sku=item.sku, unit=item.unit.name,
            quantity=r.quantity, reserved=sum((x.quantity for x in res if x.status == "active"), Decimal(0)),
            issued=Decimal(issued), available_total=avail, notes=r.notes,
            reservations=[ReservationOut.model_validate(x) for x in res]))
    return result


@router.get("/{event_id}/requirements", response_model=list[RequirementOut])
def list_requirements(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    return _requirements(db, access.get_event(db, user, event_id))


@router.post("/{event_id}/requirements", response_model=list[RequirementOut], status_code=201)
def add_requirement(event_id: uuid.UUID, body: RequirementIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> list:
    ev = _manageable(db, user, event_id)
    item = db.get(Item, body.item_id)
    if item is None or not item.is_active:
        raise bad_request("Barang tidak valid")
    db.add(EventInventoryRequirement(id=uuid.uuid4(), event_id=ev.id, **body.model_dump()))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Barang sudah ada di daftar kebutuhan; ubah jumlahnya") from exc
    return _requirements(db, ev)


@router.put("/{event_id}/requirements/{req_id}", response_model=list[RequirementOut])
def update_requirement(event_id: uuid.UUID, req_id: uuid.UUID, body: RequirementIn,
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    ev = _manageable(db, user, event_id)
    r = db.get(EventInventoryRequirement, req_id)
    if r is None or r.event_id != ev.id:
        raise not_found("Kebutuhan")
    r.quantity, r.notes = body.quantity, body.notes
    db.commit()
    return _requirements(db, ev)


@router.delete("/{event_id}/requirements/{req_id}", response_model=list[RequirementOut])
def delete_requirement(event_id: uuid.UUID, req_id: uuid.UUID, user: User = Depends(get_current_user),
                       db: Session = Depends(get_db)) -> list:
    ev = _manageable(db, user, event_id)
    r = db.get(EventInventoryRequirement, req_id)
    if r is None or r.event_id != ev.id:
        raise not_found("Kebutuhan")
    for res in db.execute(select(StockReservation).where(StockReservation.event_id == ev.id,
                                                         StockReservation.item_id == r.item_id,
                                                         StockReservation.status == "active")).scalars():
        res.status = "released"
    db.delete(r)
    db.commit()
    return _requirements(db, ev)


@router.post("/{event_id}/requirements/{req_id}/reserve", response_model=list[RequirementOut])
def reserve(event_id: uuid.UUID, req_id: uuid.UUID, body: ReserveIn, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)) -> list:
    ev = _manageable(db, user, event_id)
    r = db.get(EventInventoryRequirement, req_id)
    if r is None or r.event_id != ev.id:
        raise not_found("Kebutuhan")
    # serialise reservations per item/location to avoid double booking
    db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"{r.item_id}:{body.location_id}"))))
    free = inv.available(db, r.item_id, body.location_id)
    if body.quantity > free:
        raise bad_request(f"Stok tersedia di lokasi ini hanya {free}", "insufficient_stock")
    already = sum((x.quantity for x in db.execute(select(StockReservation).where(
        StockReservation.event_id == ev.id, StockReservation.item_id == r.item_id,
        StockReservation.status == "active")).scalars()), Decimal(0))
    if already + body.quantity > r.quantity:
        raise bad_request("Jumlah reservasi melebihi kebutuhan event")
    db.add(StockReservation(id=uuid.uuid4(), item_id=r.item_id, location_id=body.location_id, event_id=ev.id,
                            quantity=body.quantity, status="active"))
    db.commit()
    return _requirements(db, ev)


@router.post("/{event_id}/reservations/{reservation_id}/release", response_model=list[RequirementOut])
def release(event_id: uuid.UUID, reservation_id: uuid.UUID, user: User = Depends(get_current_user),
            db: Session = Depends(get_db)) -> list:
    ev = _manageable(db, user, event_id)
    res = db.get(StockReservation, reservation_id)
    if res is None or res.event_id != ev.id or res.status != "active":
        raise not_found("Reservasi")
    res.status = "released"
    db.commit()
    return _requirements(db, ev)


# ---- checklist ----------------------------------------------------------------------------

@router.get("/{event_id}/checklist", response_model=list[ChecklistOut])
def checklist(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    access.get_event(db, user, event_id)
    return list(db.execute(select(EventChecklistItem).where(EventChecklistItem.event_id == event_id)
                           .order_by(EventChecklistItem.phase, EventChecklistItem.sort_order)).scalars())


@router.post("/{event_id}/checklist", response_model=ChecklistOut, status_code=201)
def add_check(event_id: uuid.UUID, body: ChecklistIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> EventChecklistItem:
    ev = _manageable(db, user, event_id)
    n = db.execute(select(func.count()).select_from(EventChecklistItem).where(EventChecklistItem.event_id == ev.id)).scalar_one()
    item = EventChecklistItem(id=uuid.uuid4(), event_id=ev.id, sort_order=n, **body.model_dump())
    db.add(item)
    if body.assignee_id and body.assignee_id != user.id:
        notify(db, [body.assignee_id], "event_checklist", f"Checklist event {ev.name}: {body.title}",
               link=f"/events/{ev.id}", entity_type="event", entity_id=ev.id)
    db.commit()
    return item


@router.patch("/{event_id}/checklist/{item_id}", response_model=ChecklistOut)
def update_check(event_id: uuid.UUID, item_id: uuid.UUID, body: ChecklistUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> EventChecklistItem:
    ev = access.get_event(db, user, event_id)
    item = db.get(EventChecklistItem, item_id)
    if item is None or item.event_id != ev.id:
        raise not_found("Checklist")
    manage = access.can_manage_event(db, user, ev)
    data = body.model_dump(exclude_unset=True)
    if not manage:
        # assignee may only tick their own item
        if item.assignee_id != user.id or set(data) - {"is_done"}:
            raise forbidden()
    if ev.status in FINAL:
        raise bad_request("Event sudah selesai/dibatalkan")
    if "is_done" in data and data["is_done"] is not None and data["is_done"] != item.is_done:
        item.done_at = datetime.now(UTC) if data["is_done"] else None
        item.done_by = user.id if data["is_done"] else None
    for k, v in data.items():
        setattr(item, k, v)
    db.commit()
    return item


@router.delete("/{event_id}/checklist/{item_id}", response_model=Msg)
def delete_check(event_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> Msg:
    ev = _manageable(db, user, event_id)
    item = db.get(EventChecklistItem, item_id)
    if item is None or item.event_id != ev.id:
        raise not_found("Checklist")
    db.delete(item)
    db.commit()
    return Msg(message="Checklist dihapus")


# ---- evaluation ---------------------------------------------------------------------------

@router.get("/{event_id}/evaluation", response_model=EvaluationOut | None)
def get_evaluation(event_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)):  # type: ignore[no-untyped-def]
    access.get_event(db, user, event_id)
    return db.execute(select(EventEvaluation).where(EventEvaluation.event_id == event_id)).scalar_one_or_none()


@router.put("/{event_id}/evaluation", response_model=EvaluationOut)
def put_evaluation(event_id: uuid.UUID, body: EvaluationIn, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> EventEvaluation:
    ev = _manageable(db, user, event_id, allow_final=True)
    if ev.status != "completed":
        raise bad_request("Evaluasi hanya dapat diisi setelah event selesai")
    e = db.execute(select(EventEvaluation).where(EventEvaluation.event_id == ev.id)).scalar_one_or_none()
    if e is None:
        e = EventEvaluation(id=uuid.uuid4(), event_id=ev.id, **body.model_dump())
        db.add(e)
    else:
        for k, v in body.model_dump().items():
            setattr(e, k, v)
    db.commit()
    return e
