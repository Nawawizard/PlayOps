import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORM, UserRef


class StatusRef(ORM):
    id: uuid.UUID
    code: str
    name: str
    category: str
    color: str


class PriorityRef(ORM):
    id: uuid.UUID
    name: str
    level: int
    color: str


class TypeRef(ORM):
    id: uuid.UUID
    name: str


class ChecklistItemOut(ORM):
    id: uuid.UUID
    title: str
    is_done: bool
    done_at: datetime | None
    done_by: uuid.UUID | None
    sort_order: int


class TaskOut(ORM):
    id: uuid.UUID
    code: str
    title: str
    description: str | None
    task_type: TypeRef | None
    priority: PriorityRef | None
    status: StatusRef
    department_id: uuid.UUID | None
    zone_id: uuid.UUID | None
    event_id: uuid.UUID | None
    maintenance_ticket_id: uuid.UUID | None
    start_at: datetime | None
    due_at: datetime | None
    completed_at: datetime | None
    progress: int
    assignees: list[UserRef]
    watchers: list[UserRef] = []
    requires_review: bool = False
    checklist: list[ChecklistItemOut]
    is_overdue: bool = False
    created_at: datetime
    created_by: uuid.UUID | None
    created_by_name: str | None = None
    updated_at: datetime
    updated_by: uuid.UUID | None


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    task_type_id: uuid.UUID | None = None
    priority_id: uuid.UUID | None = None
    status_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None
    maintenance_ticket_id: uuid.UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    assignee_ids: list[uuid.UUID] = []
    watcher_ids: list[uuid.UUID] = []
    requires_review: bool = False
    checklist: list[str] = []


class TaskUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    task_type_id: uuid.UUID | None = None
    priority_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    requires_review: bool | None = None


class TaskStatusIn(BaseModel):
    status_id: uuid.UUID
    note: str | None = None
    progress: int | None = Field(None, ge=0, le=100)


class AssigneesIn(BaseModel):
    assignee_ids: list[uuid.UUID]


class WatchersIn(BaseModel):
    watcher_ids: list[uuid.UUID]


class ChecklistIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ChecklistUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    is_done: bool | None = None


class StatusHistoryOut(ORM):
    id: uuid.UUID
    from_status_id: uuid.UUID | None
    to_status_id: uuid.UUID
    changed_by: uuid.UUID | None
    changed_by_name: str | None = None
    changed_at: datetime
    note: str | None
