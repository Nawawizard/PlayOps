import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import get_context
from app.core.errors import bad_request
from app.models.master import StatusDefinition
from app.models.org import User
from app.models.task import Task, TaskChecklistItem, TaskStatusHistory
from app.services.notifications import notify
from app.services.numbering import next_code


def default_status(db: Session) -> StatusDefinition:
    st = db.execute(select(StatusDefinition).where(StatusDefinition.module == "task", StatusDefinition.is_active)
                    .order_by(StatusDefinition.is_default.desc(), StatusDefinition.sort_order)).scalars().first()
    if st is None:
        raise bad_request("Status tugas belum dikonfigurasi")
    return st


def task_status(db: Session, status_id: uuid.UUID) -> StatusDefinition:
    st = db.get(StatusDefinition, status_id)
    if st is None or st.module != "task" or not st.is_active:
        raise bad_request("Status tugas tidak valid")
    return st


def active_users(db: Session, ids: Iterable[uuid.UUID]) -> list[User]:
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    users = list(db.execute(select(User).where(User.id.in_(ids), User.status == "active")).unique().scalars())
    if len(users) != len(ids):
        raise bad_request("Sebagian karyawan yang ditugaskan tidak valid atau tidak aktif")
    return users


def create_task(db: Session, *, title: str, assignee_ids: Iterable[uuid.UUID] = (), checklist: Iterable[str] = (),
                status_id: uuid.UUID | None = None, **fields: object) -> Task:
    status = task_status(db, status_id) if status_id else default_status(db)
    task = Task(id=uuid.uuid4(), code=next_code(db, "TSK"), title=title, status_id=status.id, **fields)
    task.assignees = active_users(db, assignee_ids)
    task.checklist = [TaskChecklistItem(id=uuid.uuid4(), title=t, sort_order=i) for i, t in enumerate(checklist) if t.strip()]
    db.add(task)
    db.flush()
    db.add(TaskStatusHistory(id=uuid.uuid4(), task_id=task.id, from_status_id=None, to_status_id=status.id,
                             changed_by=get_context().user_id, changed_at=datetime.now(UTC), note="Dibuat"))
    notify(db, [a.id for a in task.assignees], "task_assigned", f"Tugas baru: {task.title}",
           body=f"{task.code}" + (f" — deadline {task.due_at:%d %b %Y %H:%M}" if task.due_at else ""),
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=get_context().user_id)
    return task


def change_status(db: Session, task: Task, status_id: uuid.UUID, note: str | None, progress: int | None) -> None:
    new = task_status(db, status_id)
    old_id = task.status_id
    if old_id == new.id and progress is None:
        return
    now = datetime.now(UTC)
    if old_id != new.id:
        task.status_id = new.id
        db.add(TaskStatusHistory(id=uuid.uuid4(), task_id=task.id, from_status_id=old_id, to_status_id=new.id,
                                 changed_by=get_context().user_id, changed_at=now, note=note))
    if new.category == "done":
        task.completed_at = task.completed_at or now
        task.progress = 100
    else:
        task.completed_at = None
        if progress is not None:
            task.progress = progress
    db.flush()
    db.refresh(task)
    watchers = [task.created_by] + [a.id for a in task.assignees]
    notify(db, watchers, "task_status", f"Status tugas {task.code}: {new.name}", body=note,
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=get_context().user_id)
