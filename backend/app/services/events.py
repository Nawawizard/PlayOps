import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.context import get_context
from app.core.errors import bad_request
from app.models.audit import ApprovalRequest
from app.models.event import (
    EVENT_TRANSITIONS,
    Event,
    EventChecklistItem,
    EventInventoryRequirement,
    EventStatusHistory,
    EventTeamMember,
)
from app.models.inventory import StockReservation, StockTransaction, StockTransactionLine
from app.services import approvals
from app.services.notifications import notify

STATUS_LABEL = {"draft": "Draft", "planned": "Direncanakan", "preparation": "Persiapan", "ready": "Siap",
                "ongoing": "Berlangsung", "completed": "Selesai", "cancelled": "Dibatalkan"}


def team_ids(db: Session, ev: Event) -> list[uuid.UUID]:
    ids = list(db.execute(select(EventTeamMember.user_id).where(EventTeamMember.event_id == ev.id)).scalars())
    return [i for i in {*ids, ev.pic_user_id, ev.created_by} if i]


def pending(db: Session, ev: Event, request_type: str) -> ApprovalRequest | None:
    return db.execute(select(ApprovalRequest).where(
        ApprovalRequest.entity_type == "events", ApprovalRequest.entity_id == ev.id,
        ApprovalRequest.request_type == request_type, ApprovalRequest.status == "pending")).scalars().first()


def readiness_problems(db: Session, ev: Event) -> list[str]:
    problems: list[str] = []
    open_items = db.execute(select(EventChecklistItem.title).where(
        EventChecklistItem.event_id == ev.id, EventChecklistItem.phase == "preparation",
        EventChecklistItem.is_done.is_(False))).scalars().all()
    if open_items:
        problems.append(f"{len(open_items)} checklist persiapan belum selesai")
    for req in db.execute(select(EventInventoryRequirement).where(EventInventoryRequirement.event_id == ev.id)).scalars():
        covered = sum((r.quantity for r in db.execute(select(StockReservation).where(
            StockReservation.event_id == ev.id, StockReservation.item_id == req.item_id,
            StockReservation.status.in_(("active", "consumed")))).scalars()), start=0)
        issued = sum((ln.quantity for ln in db.execute(select(StockTransactionLine).join(StockTransaction).where(
            StockTransaction.event_id == ev.id, StockTransaction.txn_type == "out",
            StockTransaction.status == "posted", StockTransactionLine.item_id == req.item_id)).scalars()), start=0)
        if max(covered, issued) < req.quantity:
            problems.append("Kebutuhan barang belum seluruhnya direservasi")
            break
    return problems


def release_reservations(db: Session, ev: Event) -> None:
    for r in db.execute(select(StockReservation).where(StockReservation.event_id == ev.id,
                                                       StockReservation.status == "active")).scalars():
        r.status = "released"


def apply_transition(db: Session, ev: Event, to: str, note: str | None) -> None:
    frm = ev.status
    ev.status = to
    if to in ("completed", "cancelled"):
        release_reservations(db, ev)
    if to == "cancelled":
        ev.cancel_reason = note
    db.add(EventStatusHistory(id=uuid.uuid4(), event_id=ev.id, from_status=frm, to_status=to,
                              changed_by=get_context().user_id, changed_at=datetime.now(UTC), note=note))
    db.flush()
    notify(db, team_ids(db, ev), "event_status", f"Event {ev.name}: {STATUS_LABEL[to]}", body=note,
           link=f"/events/{ev.id}", entity_type="event", entity_id=ev.id, exclude=get_context().user_id)


def transition(db: Session, ev: Event, to: str, note: str | None, can_approve: bool) -> str:
    """Returns 'done' or 'pending_approval'."""
    if to not in EVENT_TRANSITIONS.get(ev.status, ()):
        raise bad_request(f"Perubahan status dari {STATUS_LABEL[ev.status]} ke {STATUS_LABEL.get(to, to)} tidak diizinkan")
    if to == "cancelled" and not (note and note.strip()):
        raise bad_request("Alasan pembatalan wajib diisi")
    if to == "ready":
        problems = readiness_problems(db, ev)
        if problems:
            raise bad_request("Event belum siap: " + "; ".join(problems), "not_ready")
    if ev.status == "draft" and to == "planned" and not can_approve:
        if pending(db, ev, "event_plan"):
            raise bad_request("Rencana event sudah menunggu approval")
        approvals.create_request(db, "event_plan", "events", ev.id, f"Rencana event {ev.code} — {ev.name}",
                                 payload={"start_at": ev.start_at.isoformat(), "end_at": ev.end_at.isoformat()},
                                 department_id=ev.department_id)
        return "pending_approval"
    apply_transition(db, ev, to, note)
    return "done"


# ---- approval handlers ---------------------------------------------------------

def _plan_approved(db: Session, req: ApprovalRequest) -> None:
    ev = db.get(Event, req.entity_id)
    if ev and ev.status == "draft":
        apply_transition(db, ev, "planned", "Disetujui")


def _plan_rejected(db: Session, req: ApprovalRequest) -> None:
    pass


def _budget_approved(db: Session, req: ApprovalRequest) -> None:
    ev = db.get(Event, req.entity_id)
    if ev:
        ev.budget_approved = True
        audit.record(db, "budget_approved", "events", ev.id, after=req.payload, approval_status="approved")


def _budget_rejected(db: Session, req: ApprovalRequest) -> None:
    ev = db.get(Event, req.entity_id)
    if ev:
        ev.budget_approved = False


approvals.register("event_plan", "event.approve", _plan_approved, _plan_rejected)
approvals.register("event_budget", "event.approve", _budget_approved, _budget_rejected)
