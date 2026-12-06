import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.context import get_context
from app.core.errors import bad_request, forbidden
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
                status_id: uuid.UUID | None = None, watcher_ids: Iterable[uuid.UUID] = (), **fields: object) -> Task:
    status = task_status(db, status_id) if status_id else default_status(db)
    task = Task(id=uuid.uuid4(), code=next_code(db, "TSK"), title=title, status_id=status.id, **fields)
    task.assignees = active_users(db, assignee_ids)
    task.watchers = active_users(db, watcher_ids)
    task.checklist = [TaskChecklistItem(id=uuid.uuid4(), title=t, sort_order=i) for i, t in enumerate(checklist) if t.strip()]
    db.add(task)
    db.flush()
    db.add(TaskStatusHistory(id=uuid.uuid4(), task_id=task.id, from_status_id=None, to_status_id=status.id,
                             changed_by=get_context().user_id, changed_at=datetime.now(UTC), note="Dibuat"))
    notify(db, [a.id for a in task.assignees], "task_assigned", f"Tugas baru: {task.title}",
           body=f"{task.code}" + (f" — deadline {task.due_at:%d %b %Y %H:%M}" if task.due_at else ""),
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=get_context().user_id)
    notify(db, [w.id for w in task.watchers], "task_shared", f"Tugas dibagikan kepada Anda: {task.title}", body=task.code,
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=get_context().user_id)
    return task


REVIEW_CODE = "in_review"


def change_status(db: Session, task: Task, status_id: uuid.UUID, note: str | None, progress: int | None,
                  can_review: bool = True) -> None:
    """can_review: the actor may verify work (creator or task.manage holder who is not an assignee)."""
    new = task_status(db, status_id)
    old_id = task.status_id
    if old_id != new.id and task.requires_review:
        # Blueprint §5.3: work that needs verification goes through "In Review"; only a reviewer completes it
        # or sends it back for rework (with a note).
        if new.category == "done":
            if task.status.code != REVIEW_CODE:
                raise bad_request("Tugas ini memerlukan review: ubah status ke Menunggu Review terlebih dahulu",
                                  "review_required")
            if not can_review:
                raise forbidden("Hanya pembuat tugas atau atasan (bukan penerima tugas) yang dapat memverifikasi")
        elif task.status.code == REVIEW_CODE and new.category != "cancelled":
            if not can_review:
                raise forbidden("Tugas sedang direview; menunggu keputusan pembuat tugas atau atasan")
            if not (note and note.strip()):
                raise bad_request("Tuliskan catatan perbaikan saat mengembalikan tugas")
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
    watchers = [task.created_by] + [a.id for a in task.assignees] + [w.id for w in task.watchers]
    notify(db, watchers, "task_status", f"Status tugas {task.code}: {new.name}", body=note,
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=get_context().user_id)
