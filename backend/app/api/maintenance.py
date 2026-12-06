import uuid
from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, forbidden, not_found
from app.models.inventory import Asset, Item
from app.models.maintenance import (
    TICKET_FINISHED,
    MaintenanceSchedule,
    MaintenanceTicket,
    WorkOrder,
    WorkOrderMaterial,
)
from app.models.master import StorageLocation
from app.models.org import User
from app.schemas.common import Msg, Page
from app.schemas.ops import (
    AssignIn,
    CompleteIn,
    MaterialIn,
    ScheduleIn,
    ScheduleOut,
    TicketIn,
    TicketOut,
    TicketTransitionIn,
    TicketUpdate,
    WorkOrderIn,
    WorkOrderOut,
    WorkOrderUpdate,
)
from app.services import access
from app.services import maintenance as svc
from app.services.notifications import notify
from app.services.numbering import next_code

router = APIRouter(prefix="/maintenance", tags=["maintenance"])


def _ticket(db: Session, user: User, ticket_id: uuid.UUID) -> MaintenanceTicket:
    return access.ensure_entity_visible(db, user, "maintenance_ticket", ticket_id)  # type: ignore[return-value]


def _wo(db: Session, user: User, wo_id: uuid.UUID) -> WorkOrder:
    return access.ensure_entity_visible(db, user, "work_order", wo_id)  # type: ignore[return-value]


def _technician(db: Session, uid: uuid.UUID | None) -> None:
    if uid is None:
        return
    u = db.get(User, uid)
    if u is None or u.status != "active":
        raise bad_request("Teknisi tidak valid")


# ---- tickets -----------------------------------------------------------------------------

@router.get("/tickets", response_model=Page[TicketOut])
def list_tickets(q: str | None = None, status: str | None = None, severity: str | None = None,
                 asset_id: uuid.UUID | None = None, zone_id: uuid.UUID | None = None, mine: bool = False,
                 open_only: bool = False, params: PageParams = Depends(),
                 user: User = Depends(require("maintenance.read")), db: Session = Depends(get_db)) -> dict:
    stmt = select(MaintenanceTicket).where(access.ticket_filter(user)).order_by(MaintenanceTicket.reported_at.desc())
    if q:
        stmt = stmt.where(or_(MaintenanceTicket.title.ilike(f"%{q}%"), MaintenanceTicket.code.ilike(f"%{q}%")))
    if status:
        stmt = stmt.where(MaintenanceTicket.status.in_(status.split(",")))
    if open_only:
        stmt = stmt.where(MaintenanceTicket.status.not_in(TICKET_FINISHED))
    if severity:
        stmt = stmt.where(MaintenanceTicket.severity == severity)
    if asset_id:
        stmt = stmt.where(MaintenanceTicket.asset_id == asset_id)
    if zone_id:
        stmt = stmt.where(MaintenanceTicket.zone_id == zone_id)
    if mine:
        stmt = stmt.where(or_(MaintenanceTicket.technician_id == user.id, MaintenanceTicket.created_by == user.id))
    return paginate(db, stmt, params, transform=lambda t: svc.ticket_out(db, t))


@router.post("/tickets", response_model=TicketOut, status_code=201)
def report(body: TicketIn, user: User = Depends(require("maintenance.report")), db: Session = Depends(get_db)) -> TicketOut:
    t = svc.create_ticket(db, **body.model_dump())
    db.commit()
    return svc.ticket_out(db, t)


@router.get("/tickets/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TicketOut:
    return svc.ticket_out(db, _ticket(db, user, ticket_id))


@router.patch("/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: uuid.UUID, body: TicketUpdate, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> TicketOut:
    t = _ticket(db, user, ticket_id)
    manage = "maintenance.manage" in user.permission_codes
    if not manage and not (t.created_by == user.id and t.status == "open"):
        raise forbidden()
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, k, v)
    db.commit()
    return svc.ticket_out(db, t)


@router.post("/tickets/{ticket_id}/assign", response_model=TicketOut)
def assign(ticket_id: uuid.UUID, body: AssignIn, user: User = Depends(require("maintenance.manage")),
           db: Session = Depends(get_db)) -> TicketOut:
    t = _ticket(db, user, ticket_id)
    if t.status in TICKET_FINISHED:
        raise bad_request("Tiket sudah selesai")
    _technician(db, body.technician_id)
    t.technician_id = body.technician_id
    if t.status == "open":
        t.status = "assigned"
    notify(db, [body.technician_id], "maintenance_assigned", f"Anda ditugaskan: {t.code} {t.title}",
           body=body.note, link=f"/maintenance/tickets/{t.id}", entity_type="maintenance_ticket", entity_id=t.id,
           exclude=user.id)
    db.commit()
    return svc.ticket_out(db, t)


@router.post("/tickets/{ticket_id}/transition", response_model=TicketOut)
def transition(ticket_id: uuid.UUID, body: TicketTransitionIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> TicketOut:
    t = _ticket(db, user, ticket_id)
    manage = "maintenance.manage" in user.permission_codes
    is_tech = t.technician_id == user.id and "maintenance.work" in user.permission_codes
    sent_back = t.status == "resolved" and body.to_status == "in_progress"
    if body.to_status in ("verified", "closed", "cancelled", "open") or sent_back:
        if not manage:
            raise forbidden("Hanya koordinator maintenance yang dapat memverifikasi, menutup atau membatalkan tiket")
    elif not (manage or is_tech):
        raise forbidden()
    svc.transition_ticket(db, t, body.to_status, body.note, body.resolution)
    db.commit()
    return svc.ticket_out(db, t)


@router.get("/assets/{asset_id}/history")
def asset_history(asset_id: uuid.UUID, user: User = Depends(require("maintenance.read")),
                  db: Session = Depends(get_db)) -> dict:
    """Riwayat perbaikan per aset."""
    a = db.get(Asset, asset_id)
    if a is None:
        raise not_found("Aset")
    tickets = db.execute(select(MaintenanceTicket).where(MaintenanceTicket.asset_id == asset_id)
                         .order_by(MaintenanceTicket.reported_at.desc())).unique().scalars().all()
    wos = db.execute(select(WorkOrder).where(WorkOrder.asset_id == asset_id)
                     .order_by(WorkOrder.created_at.desc())).unique().scalars().all()
    return {"tickets": [svc.ticket_out(db, t) for t in tickets], "work_orders": [svc.wo_out(db, w) for w in wos]}


# ---- work orders -------------------------------------------------------------------------------

@router.get("/work-orders", response_model=Page[WorkOrderOut])
def list_wos(status: str | None = None, ticket_id: uuid.UUID | None = None, mine: bool = False,
             params: PageParams = Depends(), user: User = Depends(require("maintenance.read")),
             db: Session = Depends(get_db)) -> dict:
    stmt = select(WorkOrder).where(access.work_order_filter(user)).order_by(
        WorkOrder.scheduled_date.asc().nulls_last(), WorkOrder.created_at.desc())
    if status:
        stmt = stmt.where(WorkOrder.status.in_(status.split(",")))
    if ticket_id:
        stmt = stmt.where(WorkOrder.ticket_id == ticket_id)
    if mine:
        stmt = stmt.where(WorkOrder.technician_id == user.id)
    return paginate(db, stmt, params, transform=lambda w: svc.wo_out(db, w))


@router.post("/work-orders", response_model=WorkOrderOut, status_code=201)
def create_wo(body: WorkOrderIn, user: User = Depends(require("maintenance.manage")), db: Session = Depends(get_db)) -> WorkOrderOut:
    data = body.model_dump()
    if body.ticket_id:
        t = _ticket(db, user, body.ticket_id)
        data["asset_id"] = data["asset_id"] or t.asset_id
        if body.technician_id and not t.technician_id:
            t.technician_id = body.technician_id
            if t.status == "open":
                t.status = "assigned"
    _technician(db, body.technician_id)
    wo = WorkOrder(id=uuid.uuid4(), code=next_code(db, "WO"), status="planned", **data)
    db.add(wo)
    db.flush()
    notify(db, [wo.technician_id], "work_order_assigned", f"Work order {wo.code}: {wo.title}",
           link=f"/maintenance/work-orders/{wo.id}", entity_type="work_order", entity_id=wo.id, exclude=user.id)
    db.commit()
    return svc.wo_out(db, wo)


@router.get("/work-orders/{wo_id}", response_model=WorkOrderOut)
def get_wo(wo_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> WorkOrderOut:
    return svc.wo_out(db, _wo(db, user, wo_id))


@router.patch("/work-orders/{wo_id}", response_model=WorkOrderOut)
def update_wo(wo_id: uuid.UUID, body: WorkOrderUpdate, user: User = Depends(require("maintenance.manage")),
              db: Session = Depends(get_db)) -> WorkOrderOut:
    wo = _wo(db, user, wo_id)
    if wo.status in ("completed", "cancelled"):
        raise bad_request("Work order sudah selesai")
    data = body.model_dump(exclude_unset=True)
    _technician(db, data.get("technician_id"))
    if data.get("technician_id") and data["technician_id"] != wo.technician_id:
        notify(db, [data["technician_id"]], "work_order_assigned", f"Work order {wo.code}: {wo.title}",
               link=f"/maintenance/work-orders/{wo.id}", entity_type="work_order", entity_id=wo.id, exclude=user.id)
    for k, v in data.items():
        setattr(wo, k, v)
    db.commit()
    return svc.wo_out(db, wo)


def _can_work(user: User, wo: WorkOrder) -> bool:
    return "maintenance.manage" in user.permission_codes or (
        wo.technician_id == user.id and "maintenance.work" in user.permission_codes)


@router.post("/work-orders/{wo_id}/start", response_model=WorkOrderOut)
def start_wo(wo_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> WorkOrderOut:
    wo = _wo(db, user, wo_id)
    if not _can_work(user, wo):
        raise forbidden()
    if wo.status != "planned":
        raise bad_request("Work order tidak dalam status direncanakan")
    wo.status, wo.started_at = "in_progress", datetime.now(UTC)
    if wo.ticket_id:
        t = db.get(MaintenanceTicket, wo.ticket_id)
        if t and t.status == "assigned":
            svc.transition_ticket(db, t, "in_progress", f"Work order {wo.code} dimulai", None)
    db.commit()
    return svc.wo_out(db, wo)


@router.post("/work-orders/{wo_id}/complete", response_model=WorkOrderOut)
def complete_wo(wo_id: uuid.UUID, body: CompleteIn, user: User = Depends(get_current_user),
                db: Session = Depends(get_db)) -> WorkOrderOut:
    wo = _wo(db, user, wo_id)
    if not _can_work(user, wo):
        raise forbidden()
    svc.complete_work_order(db, wo, body.findings, body.actions_taken, body.labor_hours)
    db.commit()
    return svc.wo_out(db, wo)


@router.post("/work-orders/{wo_id}/cancel", response_model=WorkOrderOut)
def cancel_wo(wo_id: uuid.UUID, user: User = Depends(require("maintenance.manage")), db: Session = Depends(get_db)) -> WorkOrderOut:
    wo = _wo(db, user, wo_id)
    if wo.status in ("completed", "cancelled"):
        raise bad_request("Work order sudah selesai")
    wo.status = "cancelled"
    db.commit()
    return svc.wo_out(db, wo)


@router.post("/work-orders/{wo_id}/materials", response_model=WorkOrderOut, status_code=201)
def add_material(wo_id: uuid.UUID, body: MaterialIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> WorkOrderOut:
    wo = _wo(db, user, wo_id)
    if not _can_work(user, wo):
        raise forbidden()
    if wo.status in ("completed", "cancelled"):
        raise bad_request("Work order sudah selesai")
    if db.get(Item, body.item_id) is None or db.get(StorageLocation, body.location_id) is None:
        raise bad_request("Barang atau lokasi tidak valid")
    db.add(WorkOrderMaterial(id=uuid.uuid4(), work_order_id=wo.id, **body.model_dump()))
    db.commit()
    db.refresh(wo)
    return svc.wo_out(db, wo)


@router.delete("/work-orders/{wo_id}/materials/{material_id}", response_model=WorkOrderOut)
def remove_material(wo_id: uuid.UUID, material_id: uuid.UUID, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> WorkOrderOut:
    wo = _wo(db, user, wo_id)
    if not _can_work(user, wo):
        raise forbidden()
    m = db.get(WorkOrderMaterial, material_id)
    if m is None or m.work_order_id != wo.id or m.stock_transaction_id:
        raise bad_request("Material tidak dapat dihapus")
    db.delete(m)
    db.commit()
    db.refresh(wo)
    return svc.wo_out(db, wo)


# ---- preventive schedules ------------------------------------------------------------------------

@router.get("/schedules", response_model=list[ScheduleOut])
def list_schedules(due_only: bool = False, user: User = Depends(require("maintenance.read")),
                   db: Session = Depends(get_db)) -> list:
    stmt = select(MaintenanceSchedule).order_by(MaintenanceSchedule.next_due_date)
    if due_only:
        stmt = stmt.where(MaintenanceSchedule.is_active.is_(True), MaintenanceSchedule.next_due_date <= date.today())
    return list(db.execute(stmt).unique().scalars())


@router.post("/schedules", response_model=ScheduleOut, status_code=201)
def create_schedule(body: ScheduleIn, _: User = Depends(require("maintenance.manage")), db: Session = Depends(get_db)) -> MaintenanceSchedule:
    if db.get(Asset, body.asset_id) is None:
        raise bad_request("Aset tidak valid")
    _technician(db, body.technician_id)
    s = MaintenanceSchedule(id=uuid.uuid4(), **body.model_dump())
    db.add(s)
    db.commit()
    db.refresh(s)
    return s


@router.put("/schedules/{schedule_id}", response_model=ScheduleOut)
def update_schedule(schedule_id: uuid.UUID, body: ScheduleIn, _: User = Depends(require("maintenance.manage")),
                    db: Session = Depends(get_db)) -> MaintenanceSchedule:
    s = db.get(MaintenanceSchedule, schedule_id)
    if s is None:
        raise not_found("Jadwal")
    _technician(db, body.technician_id)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    db.refresh(s)
    return s


@router.post("/schedules/{schedule_id}/generate", response_model=WorkOrderOut)
def generate(schedule_id: uuid.UUID, _: User = Depends(require("maintenance.manage")), db: Session = Depends(get_db)) -> WorkOrderOut:
    s = db.get(MaintenanceSchedule, schedule_id)
    if s is None:
        raise not_found("Jadwal")
    wo = svc.generate_preventive(db, s)
    if wo is None:
        raise bad_request("Masih ada work order terbuka untuk jadwal ini")
    db.commit()
    return svc.wo_out(db, wo)


@router.delete("/schedules/{schedule_id}", response_model=Msg)
def deactivate_schedule(schedule_id: uuid.UUID, _: User = Depends(require("maintenance.manage")),
                        db: Session = Depends(get_db)) -> Msg:
    s = db.get(MaintenanceSchedule, schedule_id)
    if s is None:
        raise not_found("Jadwal")
    s.is_active = False
    db.commit()
    return Msg(message="Jadwal dinonaktifkan")
