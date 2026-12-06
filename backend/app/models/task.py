import uuid
from datetime import datetime

from sqlalchemy import Boolean, Column, ForeignKey, Index, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity, UUIDPk
from app.models.master import Priority, StatusDefinition, TaskType
from app.models.org import User

task_assignees = Table(
    "task_assignees",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
)

# Blueprint §3: staff can also see tasks explicitly shared with them (followers, not assignees).
task_watchers = Table(
    "task_watchers",
    Base.metadata,
    Column("task_id", ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True),
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True),
)


class Task(Base, Entity):
    __tablename__ = "tasks"
    __audited__ = True
    __table_args__ = (
        Index("ix_tasks_due_at", "due_at"),
        Index("ix_tasks_status_id", "status_id"),
        Index("ix_tasks_event_id", "event_id"),
        Index("ix_tasks_department_zone", "department_id", "zone_id"),
    )
    code: Mapped[str] = mapped_column(String(30), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    task_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("task_types.id", ondelete="SET NULL"))
    priority_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("priorities.id", ondelete="SET NULL"))
    status_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("status_definitions.id", ondelete="RESTRICT"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id", ondelete="SET NULL"))
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    maintenance_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maintenance_tickets.id", ondelete="SET NULL")
    )
    start_at: Mapped[datetime | None] = mapped_column()
    due_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    progress: Mapped[int] = mapped_column(default=0)
    # Blueprint §5.3: completion must pass through "In Review" and be verified by a supervisor/manager.
    requires_review: Mapped[bool] = mapped_column(Boolean, default=False)

    status: Mapped[StatusDefinition] = relationship(lazy="joined")
    priority: Mapped[Priority | None] = relationship(lazy="joined")
    task_type: Mapped[TaskType | None] = relationship(lazy="joined")
    assignees: Mapped[list[User]] = relationship(secondary=task_assignees, lazy="selectin")
    watchers: Mapped[list[User]] = relationship(secondary=task_watchers, lazy="selectin")
    checklist: Mapped[list["TaskChecklistItem"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="TaskChecklistItem.sort_order"
    )


class TaskChecklistItem(Base, Entity):
    __tablename__ = "task_checklist_items"
    __audited__ = True
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[datetime | None] = mapped_column()
    done_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sort_order: Mapped[int] = mapped_column(default=0)


class TaskStatusHistory(Base, UUIDPk):
    __tablename__ = "task_status_history"
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id", ondelete="CASCADE"), index=True)
    from_status_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("status_definitions.id"))
    to_status_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("status_definitions.id"))
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column()
    note: Mapped[str | None] = mapped_column(Text)
