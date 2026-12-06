"""Row-level visibility rules shared by list endpoints and detail checks.

Scope levels come from the user's role:
  all        - everything
  department - records of the user's department (+ own/assigned)
  zone       - records in the user's zones (+ own/assigned)
  own        - records the user created, is assigned to, or is on the team of
"""

import uuid
from typing import Any

from sqlalchemy import ColumnElement, and_, exists, false, or_, select, true
from sqlalchemy.orm import Session

from app.core.errors import forbidden, not_found
from app.models.event import Event, EventTeamMember
from app.models.maintenance import MaintenanceTicket, WorkOrder
from app.models.operations import OperationalReport
from app.models.org import User
from app.models.task import Task, task_assignees, task_watchers


def _in_zones(col: Any, user: User) -> ColumnElement[bool]:
    return col.in_(user.zone_ids) if user.zone_ids else false()


def _dept(col: Any, user: User) -> ColumnElement[bool]:
    return col == user.department_id if user.department_id else false()


# ---- tasks -----------------------------------------------------------------

def task_filter(user: User) -> ColumnElement[bool]:
    scope = user.role.data_scope
    if scope == "all":
        return true()
    assigned = exists().where(task_assignees.c.task_id == Task.id, task_assignees.c.user_id == user.id)
    on_team = and_(Task.event_id.is_not(None), exists().where(EventTeamMember.event_id == Task.event_id,
                                                              EventTeamMember.user_id == user.id))
    shared = exists().where(task_watchers.c.task_id == Task.id, task_watchers.c.user_id == user.id)
    own = or_(assigned, shared, Task.created_by == user.id, on_team)
    if scope == "department":
        return or_(own, _dept(Task.department_id, user))
    if scope == "zone":
        return or_(own, _in_zones(Task.zone_id, user))
    return own


def get_task(db: Session, user: User, task_id: uuid.UUID) -> Task:
    if "task.read" not in user.permission_codes:
        raise forbidden()
    task = db.execute(select(Task).where(Task.id == task_id, task_filter(user))).unique().scalar_one_or_none()
    if task is None:
        raise not_found("Tugas")
    return task


def can_manage_task(user: User, task: Task) -> bool:
    return task.created_by == user.id or "task.manage" in user.permission_codes


def is_assignee(user: User, task: Task) -> bool:
    return any(a.id == user.id for a in task.assignees)


# ---- events ----------------------------------------------------------------
# The event calendar is visible company-wide to holders of event.read (staff need
# to know the schedule); editing is limited to PIC / team leads / event.manage.

def get_event(db: Session, user: User, event_id: uuid.UUID) -> Event:
    if "event.read" not in user.permission_codes:
        raise forbidden()
    ev = db.get(Event, event_id)
    if ev is None:
        raise not_found("Event")
    return ev


def is_event_team(db: Session, user: User, ev: Event) -> bool:
    if ev.pic_user_id == user.id or ev.created_by == user.id:
        return True
    return db.execute(select(EventTeamMember.id).where(EventTeamMember.event_id == ev.id,
                                                       EventTeamMember.user_id == user.id)).first() is not None


def can_manage_event(db: Session, user: User, ev: Event) -> bool:
    if "event.manage" not in user.permission_codes:
        return ev.pic_user_id == user.id
    scope = user.role.data_scope
    if scope == "all":
        return True
    if scope == "department" and ev.department_id and ev.department_id == user.department_id:
        return True
    if scope == "zone" and ev.zone_id in user.zone_ids:
        return True
    return is_event_team(db, user, ev)


# ---- maintenance ------------------------------------------------------------

def ticket_filter(user: User) -> ColumnElement[bool]:
    scope = user.role.data_scope
    if scope == "all":
        return true()
    own = or_(MaintenanceTicket.created_by == user.id, MaintenanceTicket.technician_id == user.id,
              exists().where(WorkOrder.ticket_id == MaintenanceTicket.id, WorkOrder.technician_id == user.id))
    if "maintenance.manage" in user.permission_codes and scope == "department":
        return true()
    if scope in ("zone", "department"):
        return or_(own, _in_zones(MaintenanceTicket.zone_id, user))
    return own


def work_order_filter(user: User) -> ColumnElement[bool]:
    scope = user.role.data_scope
    if scope == "all" or ("maintenance.manage" in user.permission_codes and scope == "department"):
        return true()
    return or_(WorkOrder.technician_id == user.id, WorkOrder.created_by == user.id)


# ---- operational reports -----------------------------------------------------

def report_filter(user: User) -> ColumnElement[bool]:
    scope = user.role.data_scope
    if scope == "all":
        return true()
    own = OperationalReport.created_by == user.id
    if scope == "department":
        same_dept = exists().where(User.id == OperationalReport.created_by, _dept(User.department_id, user))
        return or_(own, same_dept, _in_zones(OperationalReport.zone_id, user))
    if scope == "zone":
        return or_(own, _in_zones(OperationalReport.zone_id, user))
    return own


# ---- generic entity check for comments / attachments -------------------------

def ensure_entity_visible(db: Session, user: User, entity_type: str, entity_id: uuid.UUID) -> object:
    from app.models.common import Announcement
    if entity_type == "task":
        return get_task(db, user, entity_id)
    if entity_type in ("event", "event_evaluation"):
        if entity_type == "event_evaluation":
            from app.models.event import EventEvaluation
            evl = db.get(EventEvaluation, entity_id)
            if evl is None:
                raise not_found("Evaluasi")
            entity_id = evl.event_id
        return get_event(db, user, entity_id)
    if entity_type == "maintenance_ticket":
        t = db.execute(select(MaintenanceTicket).where(MaintenanceTicket.id == entity_id, ticket_filter(user))).unique().scalar_one_or_none()
        if t is None or "maintenance.read" not in user.permission_codes:
            raise not_found("Tiket")
        return t
    if entity_type == "work_order":
        wo = db.execute(select(WorkOrder).where(WorkOrder.id == entity_id, work_order_filter(user))).unique().scalar_one_or_none()
        if wo is None or "maintenance.read" not in user.permission_codes:
            raise not_found("Work order")
        return wo
    if entity_type == "operational_report":
        r = db.execute(select(OperationalReport).where(OperationalReport.id == entity_id, report_filter(user))).unique().scalar_one_or_none()
        if r is None or "operations.read" not in user.permission_codes:
            raise not_found("Laporan")
        return r
    if entity_type in ("stock_transaction", "asset"):
        if "inventory.read" not in user.permission_codes:
            raise forbidden()
        from app.models.inventory import Asset, StockTransaction
        obj = db.get(StockTransaction if entity_type == "stock_transaction" else Asset, entity_id)
        if obj is None:
            raise not_found()
        return obj
    if entity_type == "announcement":
        a = db.get(Announcement, entity_id)
        if a is None:
            raise not_found("Pengumuman")
        return a
    raise not_found()


def entity_watchers(db: Session, entity_type: str, obj: object) -> list[uuid.UUID]:
    """Users to notify when someone comments on / attaches to an entity."""
    ids: list[uuid.UUID | None] = [getattr(obj, "created_by", None)]
    if isinstance(obj, Task):
        ids += [a.id for a in obj.assignees]
        ids += [w.id for w in obj.watchers]
    elif isinstance(obj, Event):
        ids.append(obj.pic_user_id)
        ids += list(db.execute(select(EventTeamMember.user_id).where(EventTeamMember.event_id == obj.id)).scalars())
    elif isinstance(obj, MaintenanceTicket | WorkOrder):
        ids.append(obj.technician_id)
    return [i for i in ids if i]
