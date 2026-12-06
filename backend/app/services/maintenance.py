import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import get_context
from app.core.errors import bad_request
from app.models.inventory import Asset, StockTransaction, StockTransactionLine
from app.models.maintenance import (
    TICKET_FINISHED,
    TICKET_TRANSITIONS,
    MaintenanceSchedule,
    MaintenanceTicket,
    WorkOrder,
)
from app.models.org import User
from app.schemas.ops import TicketOut, WorkOrderOut
from app.services import inventory as inv
from app.services.notifications import notify, users_with_permission
from app.services.numbering import next_code


def _name(db: Session, uid: uuid.UUID | None) -> str | None:
    return db.execute(select(User.full_name).where(User.id == uid)).scalar_one_or_none() if uid else None


def ticket_out(db: Session, t: MaintenanceTicket) -> TicketOut:
    return TicketOut.model_validate(t).model_copy(update={
        "technician_name": _name(db, t.technician_id), "reporter_name": _name(db, t.created_by),
        "verifier_name": _name(db, t.verified_by)})


def wo_out(db: Session, w: WorkOrder) -> WorkOrderOut:
    return WorkOrderOut.model_validate(w).model_copy(update={"technician_name": _name(db, w.technician_id)})


def create_ticket(db: Session, *, title: str, description: str, asset_id: uuid.UUID | None = None,
                  zone_id: uuid.UUID | None = None, severity: str = "medium", priority_id: uuid.UUID | None = None,
                  asset_out_of_service: bool = False) -> MaintenanceTicket:
    asset = db.get(Asset, asset_id) if asset_id else None
    if asset_id and asset is None:
        raise bad_request("Aset tidak valid")
    t = MaintenanceTicket(id=uuid.uuid4(), code=next_code(db, "MNT"), title=title, description=description,
                          asset_id=asset_id, zone_id=zone_id or (asset.zone_id if asset else None), severity=severity,
                          priority_id=priority_id, status="open", reported_at=datetime.now(UTC),
                          asset_out_of_service=asset_out_of_service)
    db.add(t)
    if asset and asset_out_of_service and asset.status == "operational":
        asset.status = "broken"
    db.flush()
    notify(db, users_with_permission(db, "maintenance.manage"), "maintenance_reported",
           f"Laporan kerusakan {t.code}: {t.title}", body=f"Tingkat: {severity}", link=f"/maintenance/tickets/{t.id}",
           entity_type="maintenance_ticket", entity_id=t.id, exclude=get_context().user_id)
    return t


def transition_ticket(db: Session, t: MaintenanceTicket, to: str, note: str | None, resolution: str | None) -> None:
    if to not in TICKET_TRANSITIONS.get(t.status, ()):
        raise bad_request(f"Perubahan status {t.status} → {to} tidak diizinkan")
    if to == "assigned" and not t.technician_id:
        raise bad_request("Tugaskan teknisi terlebih dahulu")
    if to == "resolved":
        if not (resolution and resolution.strip()):
            raise bad_request("Uraian perbaikan wajib diisi")
        t.resolution = resolution
        t.resolved_at = datetime.now(UTC)
    if to == "cancelled" and not (note and note.strip()):
        raise bad_request("Alasan pembatalan wajib diisi")
    actor = get_context().user_id
    if to == "verified":
        # Separation of duties: the technician who did the repair cannot verify it.
        if actor is not None and actor == t.technician_id:
            raise bad_request("Verifikasi harus dilakukan oleh pihak selain teknisi yang mengerjakan", "self_verification")
        t.verified_by, t.verified_at = actor, datetime.now(UTC)
    if t.status == "resolved" and to == "in_progress":
        if not (note and note.strip()):
            raise bad_request("Jelaskan alasan perbaikan dikembalikan")
        t.resolved_at = None
    asset = db.get(Asset, t.asset_id) if t.asset_id else None
    if asset:
        if to == "in_progress" and asset.status in ("operational", "broken") and t.asset_out_of_service:
            asset.status = "maintenance"
        if to in TICKET_FINISHED and asset.status in ("broken", "maintenance"):
            open_other = db.execute(select(MaintenanceTicket.id).where(
                MaintenanceTicket.asset_id == asset.id, MaintenanceTicket.id != t.id,
                MaintenanceTicket.asset_out_of_service.is_(True),
                MaintenanceTicket.status.not_in(TICKET_FINISHED))).first()
            if not open_other:
                asset.status = "operational"
    t.status = to
    db.flush()
    notify(db, [t.created_by, t.technician_id], "maintenance_status", f"Tiket {t.code}: {to}",
           body=resolution or note, link=f"/maintenance/tickets/{t.id}", entity_type="maintenance_ticket",
           entity_id=t.id, exclude=get_context().user_id)


def complete_work_order(db: Session, wo: WorkOrder, findings: str | None, actions: str, hours: Decimal | None) -> None:
    if wo.status not in ("planned", "in_progress"):
        raise bad_request("Work order tidak dapat diselesaikan")
    pending = [m for m in wo.materials if m.stock_transaction_id is None]
    if pending:
        txn = StockTransaction(
            id=uuid.uuid4(), code=next_code(db, "GIS"), txn_type="out", status="draft", txn_date=date.today(),
            reference=wo.code, notes=f"Material work order {wo.code}", work_order_id=wo.id,
            lines=[StockTransactionLine(id=uuid.uuid4(), item_id=m.item_id, from_location_id=m.location_id,
                                        quantity=m.quantity) for m in pending])
        db.add(txn)
        db.flush()
        inv.post_transaction(db, txn)
        for m in pending:
            m.stock_transaction_id = txn.id
    now = datetime.now(UTC)
    wo.status = "completed"
    wo.started_at = wo.started_at or now
    wo.completed_at = now
    wo.findings, wo.actions_taken, wo.labor_hours = findings, actions, hours
    if wo.schedule_id:
        sch = db.get(MaintenanceSchedule, wo.schedule_id)
        if sch:
            sch.last_done_date = date.today()
            sch.next_due_date = date.today() + timedelta(days=sch.frequency_days)
    db.flush()
    notify(db, [wo.created_by], "work_order_completed", f"Work order {wo.code} selesai", body=actions[:200],
           link=f"/maintenance/work-orders/{wo.id}", entity_type="work_order", entity_id=wo.id,
           exclude=get_context().user_id)


def generate_preventive(db: Session, sch: MaintenanceSchedule) -> WorkOrder | None:
    """Create the next preventive work order unless one is already open."""
    open_wo = db.execute(select(WorkOrder.id).where(WorkOrder.schedule_id == sch.id,
                                                    WorkOrder.status.in_(("planned", "in_progress")))).first()
    if open_wo:
        return None
    wo = WorkOrder(id=uuid.uuid4(), code=next_code(db, "WO"), wo_type="preventive", schedule_id=sch.id,
                   asset_id=sch.asset_id, title=f"Perawatan rutin: {sch.title}", instructions=sch.description,
                   technician_id=sch.technician_id, status="planned", scheduled_date=sch.next_due_date)
    db.add(wo)
    db.flush()
    notify(db, [sch.technician_id], "work_order_assigned", f"Work order perawatan {wo.code}",
           body=f"Jadwal {sch.next_due_date:%d %b %Y}", link=f"/maintenance/work-orders/{wo.id}",
           entity_type="work_order", entity_id=wo.id)
    return wo
