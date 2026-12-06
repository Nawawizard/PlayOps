import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, forbidden, not_found
from app.models.master import Priority, StatusDefinition
from app.models.org import User
from app.models.task import Task, TaskChecklistItem, TaskStatusHistory, task_assignees
from app.schemas.common import Msg, Page
from app.schemas.task import (
    AssigneesIn,
    ChecklistIn,
    ChecklistItemOut,
    ChecklistUpdate,
    StatusHistoryOut,
    TaskCreate,
    TaskOut,
    TaskStatusIn,
    TaskUpdate,
    WatchersIn,
)
from app.services import access
from app.services.notifications import notify
from app.services.tasks import active_users, change_status, create_task

router = APIRouter(prefix="/tasks", tags=["tasks"])


def out(db: Session, task: Task) -> TaskOut:
    o = TaskOut.model_validate(task)
    now = datetime.now(UTC)
    overdue = bool(task.due_at and task.due_at < now and task.status.category not in ("done", "cancelled"))
    name = db.execute(select(User.full_name).where(User.id == task.created_by)).scalar_one_or_none() if task.created_by else None
    return o.model_copy(update={"is_overdue": overdue, "created_by_name": name})


@router.get("", response_model=Page[TaskOut])
def list_tasks(
    q: str | None = None, status_id: uuid.UUID | None = None, category: str | None = None,
    priority_id: uuid.UUID | None = None, assignee_id: uuid.UUID | None = None, mine: bool = False,
    event_id: uuid.UUID | None = None, zone_id: uuid.UUID | None = None, department_id: uuid.UUID | None = None,
    overdue: bool = False, open_only: bool = False, sort: str = "due_at",
    params: PageParams = Depends(), user: User = Depends(require("task.read")), db: Session = Depends(get_db),
) -> dict:
    stmt = select(Task).join(StatusDefinition, Task.status_id == StatusDefinition.id).where(access.task_filter(user))
    if q:
        stmt = stmt.where(or_(Task.title.ilike(f"%{q}%"), Task.code.ilike(f"%{q}%")))
    if status_id:
        stmt = stmt.where(Task.status_id == status_id)
    if category:
        stmt = stmt.where(StatusDefinition.category == category)
    if open_only or overdue:
        stmt = stmt.where(StatusDefinition.category.not_in(("done", "cancelled")))
    if overdue:
        stmt = stmt.where(Task.due_at < datetime.now(UTC))
    if priority_id:
        stmt = stmt.where(Task.priority_id == priority_id)
    if mine:
        assignee_id = user.id
    if assignee_id:
        stmt = stmt.where(exists().where(task_assignees.c.task_id == Task.id, task_assignees.c.user_id == assignee_id))
    for col, val in ((Task.event_id, event_id), (Task.zone_id, zone_id), (Task.department_id, department_id)):
        if val:
            stmt = stmt.where(col == val)
    if sort == "priority":
        stmt = stmt.outerjoin(Priority, Task.priority_id == Priority.id).order_by(Priority.level.desc().nulls_last(), Task.due_at.asc().nulls_last())
    elif sort == "created":
        stmt = stmt.order_by(Task.created_at.desc())
    else:
        stmt = stmt.order_by(Task.due_at.asc().nulls_last(), Task.created_at.desc())
    return paginate(db, stmt, params, transform=lambda t: out(db, t))


@router.post("", response_model=TaskOut, status_code=201)
def create(body: TaskCreate, user: User = Depends(require("task.create")), db: Session = Depends(get_db)) -> TaskOut:
    if body.event_id:
        ev = access.get_event(db, user, body.event_id)
        if not access.can_manage_event(db, user, ev) and not access.is_event_team(db, user, ev):
            raise forbidden("Anda bukan tim event ini")
    data = body.model_dump(exclude={"title", "assignee_ids", "watcher_ids", "checklist", "status_id"})
    if user.role.data_scope == "department" and not data.get("department_id"):
        data["department_id"] = user.department_id
    task = create_task(db, title=body.title, assignee_ids=body.assignee_ids, checklist=body.checklist,
                       status_id=body.status_id, watcher_ids=body.watcher_ids, **data)
    db.commit()
    return out(db, db.get(Task, task.id))


@router.get("/{task_id}", response_model=TaskOut)
def get(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> TaskOut:
    return out(db, access.get_task(db, user, task_id))


@router.patch("/{task_id}", response_model=TaskOut)
def update(task_id: uuid.UUID, body: TaskUpdate, user: User = Depends(get_current_user),
           db: Session = Depends(get_db)) -> TaskOut:
    task = access.get_task(db, user, task_id)
    if not access.can_manage_task(user, task):
        raise forbidden("Hanya pembuat tugas atau atasan yang dapat mengubah detail tugas")
    old_due = task.due_at
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(task, k, v)
    if "due_at" in body.model_fields_set and task.due_at != old_due:
        notify(db, [a.id for a in task.assignees], "task_deadline_changed", f"Deadline tugas {task.code} diubah",
               body=f"{task.due_at:%d %b %Y %H:%M}" if task.due_at else "Deadline dihapus",
               link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=user.id)
    db.commit()
    return out(db, task)


@router.post("/{task_id}/status", response_model=TaskOut)
def set_status(task_id: uuid.UUID, body: TaskStatusIn, user: User = Depends(get_current_user),
               db: Session = Depends(get_db)) -> TaskOut:
    task = access.get_task(db, user, task_id)
    if not (access.is_assignee(user, task) or access.can_manage_task(user, task)):
        raise forbidden("Hanya penerima tugas atau atasan yang dapat mengubah status")
    can_review = access.can_manage_task(user, task) and not access.is_assignee(user, task)
    change_status(db, task, body.status_id, body.note, body.progress, can_review=can_review)
    db.commit()
    return out(db, task)


@router.put("/{task_id}/assignees", response_model=TaskOut)
def set_assignees(task_id: uuid.UUID, body: AssigneesIn, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> TaskOut:
    task = access.get_task(db, user, task_id)
    if not access.can_manage_task(user, task):
        raise forbidden()
    before = {a.id for a in task.assignees}
    task.assignees = active_users(db, body.assignee_ids)
    added = [a.id for a in task.assignees if a.id not in before]
    notify(db, added, "task_assigned", f"Anda ditugaskan: {task.title}", body=task.code,
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=user.id)
    db.commit()
    return out(db, task)


@router.put("/{task_id}/watchers", response_model=TaskOut)
def set_watchers(task_id: uuid.UUID, body: WatchersIn, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> TaskOut:
    """Share a task with colleagues who are not assignees (Blueprint §3)."""
    task = access.get_task(db, user, task_id)
    if not access.can_manage_task(user, task):
        raise forbidden()
    before = {w.id for w in task.watchers}
    task.watchers = active_users(db, body.watcher_ids)
    added = [w.id for w in task.watchers if w.id not in before]
    notify(db, added, "task_shared", f"Tugas dibagikan kepada Anda: {task.title}", body=task.code,
           link=f"/tasks/{task.id}", entity_type="task", entity_id=task.id, exclude=user.id)
    db.commit()
    return out(db, task)


@router.get("/{task_id}/history", response_model=list[StatusHistoryOut])
def history(task_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list:
    access.get_task(db, user, task_id)
    rows = db.execute(select(TaskStatusHistory, User.full_name).outerjoin(User, User.id == TaskStatusHistory.changed_by)
                      .where(TaskStatusHistory.task_id == task_id).order_by(TaskStatusHistory.changed_at)).all()
    return [StatusHistoryOut.model_validate(h).model_copy(update={"changed_by_name": n}) for h, n in rows]


@router.post("/{task_id}/checklist", response_model=ChecklistItemOut, status_code=201)
def add_check(task_id: uuid.UUID, body: ChecklistIn, user: User = Depends(get_current_user),
              db: Session = Depends(get_db)) -> TaskChecklistItem:
    task = access.get_task(db, user, task_id)
    if not (access.is_assignee(user, task) or access.can_manage_task(user, task)):
        raise forbidden()
    item = TaskChecklistItem(id=uuid.uuid4(), task_id=task.id, title=body.title, sort_order=len(task.checklist))
    db.add(item)
    db.commit()
    return item


@router.patch("/{task_id}/checklist/{item_id}", response_model=ChecklistItemOut)
def update_check(task_id: uuid.UUID, item_id: uuid.UUID, body: ChecklistUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> TaskChecklistItem:
    task = access.get_task(db, user, task_id)
    if not (access.is_assignee(user, task) or access.can_manage_task(user, task)):
        raise forbidden()
    item = db.get(TaskChecklistItem, item_id)
    if item is None or item.task_id != task.id:
        raise not_found("Checklist")
    if body.title is not None:
        item.title = body.title
    if body.is_done is not None and body.is_done != item.is_done:
        item.is_done = body.is_done
        item.done_at = datetime.now(UTC) if body.is_done else None
        item.done_by = user.id if body.is_done else None
    db.flush()
    total = len(task.checklist)
    if total and task.status.category not in ("done", "cancelled"):
        task.progress = round(100 * sum(1 for c in task.checklist if c.is_done) / total)
    db.commit()
    return item


@router.delete("/{task_id}/checklist/{item_id}", response_model=Msg)
def delete_check(task_id: uuid.UUID, item_id: uuid.UUID, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> Msg:
    task = access.get_task(db, user, task_id)
    if not access.can_manage_task(user, task):
        raise forbidden()
    item = db.get(TaskChecklistItem, item_id)
    if item is None or item.task_id != task.id:
        raise not_found("Checklist")
    db.delete(item)
    db.commit()
    return Msg(message="Checklist dihapus")


@router.delete("/{task_id}", response_model=Msg)
def delete(task_id: uuid.UUID, user: User = Depends(require("task.manage")), db: Session = Depends(get_db)) -> Msg:
    task = access.get_task(db, user, task_id)
    if user.role.data_scope != "all" and task.created_by != user.id:
        raise forbidden("Gunakan status Dibatalkan untuk tugas ini")
    if task.status.category not in ("open", "cancelled"):
        raise bad_request("Tugas yang sudah berjalan tidak dapat dihapus; ubah status menjadi Dibatalkan")
    db.delete(task)
    db.commit()
    return Msg(message="Tugas dihapus")
