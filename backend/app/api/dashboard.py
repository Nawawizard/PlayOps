from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import exists, false, func, or_, select
from sqlalchemy.orm import Session

from app.api.comms import _visible_announcements
from app.api.inventory import on_hand_sq
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.models.audit import ApprovalRequest, AuditLog
from app.models.common import Announcement, Notification
from app.models.event import Event, EventTeamMember
from app.models.inventory import Item
from app.models.maintenance import MaintenanceTicket, WorkOrder
from app.models.master import Priority, StatusDefinition
from app.models.operations import OperationalReport
from app.models.org import User, Zone
from app.models.task import Task, task_assignees
from app.services import access

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
OPEN_T = ("resolved", "closed", "cancelled")


def _event(e: Event) -> dict:
    return {"id": e.id, "code": e.code, "name": e.name, "status": e.status, "start_at": e.start_at,
            "end_at": e.end_at, "venue": e.venue, "zone_id": e.zone_id}


def _task(t: Task, now: datetime) -> dict:
    return {"id": t.id, "code": t.code, "title": t.title, "due_at": t.due_at, "status": t.status.name,
            "status_color": t.status.color, "category": t.status.category, "progress": t.progress,
            "priority": t.priority.name if t.priority else None,
            "priority_color": t.priority.color if t.priority else None,
            "is_overdue": bool(t.due_at and t.due_at < now)}


@router.get("/manager")
def manager(user: User = Depends(require("dashboard.manager")), db: Session = Depends(get_db)) -> dict:
    now = datetime.now(UTC)
    open_task = (select(Task).join(StatusDefinition, StatusDefinition.id == Task.status_id)
                 .where(StatusDefinition.category.not_in(("done", "cancelled")), access.task_filter(user)))
    count = lambda stmt: db.execute(select(func.count()).select_from(stmt.order_by(None).subquery())).scalar_one()  # noqa: E731
    overdue_stmt = open_task.where(Task.due_at < now)
    low_items = db.execute(select(Item, func.coalesce(on_hand_sq.c.qty, 0))
                           .outerjoin(on_hand_sq, on_hand_sq.c.item_id == Item.id)
                           .where(Item.is_active.is_(True), func.coalesce(on_hand_sq.c.qty, 0) < Item.min_stock)
                           .order_by(Item.name).limit(10)).unique().all()
    low_count = db.execute(select(func.count()).select_from(
        select(Item.id).outerjoin(on_hand_sq, on_hand_sq.c.item_id == Item.id)
        .where(Item.is_active.is_(True), func.coalesce(on_hand_sq.c.qty, 0) < Item.min_stock).subquery())).scalar_one()
    tickets = db.execute(select(MaintenanceTicket.severity, func.count()).where(MaintenanceTicket.status.not_in(OPEN_T))
                         .group_by(MaintenanceTicket.severity)).all()
    pending_appr = db.execute(select(func.count()).select_from(ApprovalRequest)
                              .where(ApprovalRequest.status == "pending")).scalar_one()
    active = db.execute(select(Event).where(Event.status == "ongoing").order_by(Event.start_at)).unique().scalars().all()
    upcoming = db.execute(select(Event).where(Event.start_at >= now, Event.start_at <= now + timedelta(days=30),
                                              Event.status.not_in(("completed", "cancelled")))
                          .order_by(Event.start_at).limit(8)).unique().scalars().all()
    overdue_list = db.execute(overdue_stmt.order_by(Task.due_at).limit(8)).unique().scalars().all()
    recent = db.execute(select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.actor_user_id)
                        .order_by(AuditLog.occurred_at.desc()).limit(15)).all()
    since = now - timedelta(days=7)
    top = db.execute(select(User.id, User.full_name, func.count()).join(AuditLog, AuditLog.actor_user_id == User.id)
                     .where(AuditLog.occurred_at >= since).group_by(User.id, User.full_name)
                     .order_by(func.count().desc()).limit(8)).all()
    inactive_7d = db.execute(select(func.count()).select_from(User).where(
        User.status == "active", ~exists().where(AuditLog.actor_user_id == User.id, AuditLog.occurred_at >= since))).scalar_one()

    zones = []
    today = date.today()
    for z in db.execute(select(Zone).where(Zone.is_active.is_(True)).order_by(Zone.name)).scalars():
        rep = db.execute(select(OperationalReport).where(OperationalReport.zone_id == z.id,
                                                         OperationalReport.report_date == today)
                         .order_by(OperationalReport.created_at.desc())).unique().scalars().first()
        zones.append({
            "id": z.id, "name": z.name,
            "open_tasks": count(open_task.where(Task.zone_id == z.id)),
            "overdue_tasks": count(overdue_stmt.where(Task.zone_id == z.id)),
            "open_tickets": db.execute(select(func.count()).select_from(MaintenanceTicket).where(
                MaintenanceTicket.zone_id == z.id, MaintenanceTicket.status.not_in(OPEN_T))).scalar_one(),
            "events_today": db.execute(select(func.count()).select_from(Event).where(
                Event.zone_id == z.id, Event.start_at < datetime.combine(today + timedelta(days=1), datetime.min.time(), UTC),
                Event.end_at >= datetime.combine(today, datetime.min.time(), UTC),
                Event.status.not_in(("cancelled",)))).scalar_one(),
            "today_condition": rep.condition if rep else None,
            "today_visitors": rep.visitor_count if rep else None,
        })
    return {
        "kpi": {
            "active_events": len(active), "upcoming_events": len(upcoming),
            "pending_tasks": count(open_task), "overdue_tasks": count(overdue_stmt),
            "critical_stock": low_count, "open_maintenance": sum(n for _, n in tickets),
            "pending_approvals": pending_appr,
            "open_work_orders": db.execute(select(func.count()).select_from(WorkOrder).where(
                WorkOrder.status.in_(("planned", "in_progress")))).scalar_one(),
        },
        "maintenance_by_severity": {s: n for s, n in tickets},
        "active_events": [_event(e) for e in active],
        "upcoming_events": [_event(e) for e in upcoming],
        "overdue_tasks": [_task(t, now) for t in overdue_list],
        "critical_stock": [{"id": i.id, "sku": i.sku, "name": i.name, "on_hand": q, "min_stock": i.min_stock,
                            "unit": i.unit.name} for i, q in low_items],
        "recent_activity": [{"id": a.id, "actor": n, "action": a.action, "entity_type": a.entity_type,
                             "entity_id": a.entity_id, "occurred_at": a.occurred_at} for a, n in recent],
        "employee_activity": [{"user_id": i, "name": n, "actions": c} for i, n, c in top],
        "inactive_employees_7d": inactive_7d,
        "zones": zones,
    }


@router.get("/staff")
def staff(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    now = datetime.now(UTC)
    mine = (select(Task).join(StatusDefinition, StatusDefinition.id == Task.status_id)
            .outerjoin(Priority, Priority.id == Task.priority_id)
            .where(StatusDefinition.category.not_in(("done", "cancelled")),
                   exists().where(task_assignees.c.task_id == Task.id, task_assignees.c.user_id == user.id)))
    tasks = db.execute(mine.order_by(Task.due_at.asc().nulls_last(), Priority.level.desc().nulls_last()).limit(20)).unique().scalars().all()
    deadlines = [t for t in tasks if t.due_at and t.due_at <= now + timedelta(days=3)]
    team = select(EventTeamMember.event_id).where(EventTeamMember.user_id == user.id)
    events: list[Event] = []
    if "event.read" in user.permission_codes:
        events = db.execute(select(Event).where(
            Event.end_at >= now, Event.status.not_in(("completed", "cancelled")),
            or_(Event.id.in_(team), Event.pic_user_id == user.id,
                Event.zone_id.in_(user.zone_ids) if user.zone_ids else false()))
            .order_by(Event.start_at).limit(8)).unique().scalars().all()  # type: ignore[assignment]
    notifs = db.execute(select(Notification).where(Notification.user_id == user.id)
                        .order_by(Notification.created_at.desc()).limit(8)).scalars().all()
    unread = db.execute(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None))).scalar_one()
    ann = db.execute(_visible_announcements(user).order_by(
        Announcement.is_pinned.desc(), Announcement.publish_at.desc()).limit(5)).scalars().all()
    done_week = db.execute(select(func.count()).select_from(Task).join(StatusDefinition, StatusDefinition.id == Task.status_id)
                           .where(StatusDefinition.category == "done", Task.completed_at >= now - timedelta(days=7),
                                  exists().where(task_assignees.c.task_id == Task.id,
                                                 task_assignees.c.user_id == user.id))).scalar_one()
    my_tickets = []
    if "maintenance.work" in user.permission_codes:
        my_tickets = [{"id": t.id, "code": t.code, "title": t.title, "status": t.status, "severity": t.severity}
                      for t in db.execute(select(MaintenanceTicket).where(
                          MaintenanceTicket.technician_id == user.id, MaintenanceTicket.status.not_in(OPEN_T))
                          .order_by(MaintenanceTicket.reported_at)).unique().scalars()]
    return {
        "kpi": {"open_tasks": len(tasks), "due_soon": len(deadlines),
                "overdue": sum(1 for t in tasks if t.due_at and t.due_at < now), "done_this_week": done_week,
                "unread_notifications": unread},
        "my_tasks": [_task(t, now) for t in tasks],
        "deadlines": [_task(t, now) for t in deadlines],
        "events": [_event(e) for e in events],
        "notifications": [{"id": n.id, "title": n.title, "body": n.body, "link": n.link, "created_at": n.created_at,
                           "read_at": n.read_at} for n in notifs],
        "announcements": [{"id": a.id, "title": a.title, "body": a.body, "is_pinned": a.is_pinned,
                           "publish_at": a.publish_at} for a in ann],
        "my_tickets": my_tickets,
    }
