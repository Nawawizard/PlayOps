"""Periodic jobs: deadline reminders, overdue alerts, event reminders,
preventive maintenance work orders.

Runs inside the API process every 15 minutes (see app.main) and can also be run
from cron/hosting scheduler: `python -m app.cli run-jobs`. A Postgres advisory
lock ensures only one instance executes a cycle at a time, and notifications are
de-duplicated per entity per day, so running it more often is harmless."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import exists, func, select, text
from sqlalchemy.orm import Session

from app.models.common import Notification
from app.models.event import Event
from app.models.maintenance import MaintenanceSchedule
from app.models.master import StatusDefinition
from app.models.task import Task
from app.services import events as event_svc
from app.services.maintenance import generate_preventive
from app.services.notifications import notify

LOCK_KEY = 0x504C4159  # "PLAY"


def _already(db: Session, type_: str, entity_id, since: datetime) -> bool:  # type: ignore[no-untyped-def]
    return db.execute(select(exists().where(Notification.type == type_, Notification.entity_id == entity_id,
                                            Notification.created_at >= since))).scalar_one()


def run_jobs(db: Session) -> dict[str, int]:
    got = db.execute(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": LOCK_KEY}).scalar_one()
    if not got:
        return {"skipped": 1}
    now = datetime.now(UTC)
    day_start = now - timedelta(hours=20)
    stats = {"deadline": 0, "overdue": 0, "event": 0, "preventive": 0}
    open_tasks = (select(Task).join(StatusDefinition, StatusDefinition.id == Task.status_id)
                  .where(StatusDefinition.category.not_in(("done", "cancelled")), Task.due_at.is_not(None)))
    for t in db.execute(open_tasks.where(Task.due_at > now, Task.due_at <= now + timedelta(hours=24))).unique().scalars():
        if not _already(db, "task_deadline", t.id, day_start):
            notify(db, [a.id for a in t.assignees], "task_deadline", f"Deadline < 24 jam: {t.title}",
                   body=f"{t.code} — {t.due_at:%d %b %H:%M}", link=f"/tasks/{t.id}", entity_type="task", entity_id=t.id)
            stats["deadline"] += 1
    for t in db.execute(open_tasks.where(Task.due_at <= now)).unique().scalars():
        if not _already(db, "task_overdue", t.id, day_start):
            notify(db, [a.id for a in t.assignees] + [t.created_by], "task_overdue", f"Tugas terlambat: {t.title}",
                   body=t.code, link=f"/tasks/{t.id}", entity_type="task", entity_id=t.id)
            stats["overdue"] += 1
    for ev in db.execute(select(Event).where(Event.start_at > now, Event.start_at <= now + timedelta(hours=24),
                                             Event.status.not_in(("completed", "cancelled")))).unique().scalars():
        if not _already(db, "event_reminder", ev.id, day_start):
            notify(db, event_svc.team_ids(db, ev), "event_reminder", f"Event besok: {ev.name}",
                   body=f"Mulai {ev.start_at:%d %b %H:%M}; status {ev.status}", link=f"/events/{ev.id}",
                   entity_type="event", entity_id=ev.id)
            stats["event"] += 1
    horizon = date.today() + timedelta(days=3)
    for sch in db.execute(select(MaintenanceSchedule).where(MaintenanceSchedule.is_active.is_(True),
                                                            MaintenanceSchedule.next_due_date <= horizon)).unique().scalars():
        if generate_preventive(db, sch):
            stats["preventive"] += 1
    db.commit()
    return stats


def count_notifications(db: Session) -> int:
    return db.execute(select(func.count()).select_from(Notification)).scalar_one()
