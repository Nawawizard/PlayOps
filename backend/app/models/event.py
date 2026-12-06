import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity, UUIDPk
from app.models.master import EventType
from app.models.org import User

EVENT_STATUSES = ("draft", "planned", "preparation", "ready", "ongoing", "completed", "cancelled")

# Allowed workflow transitions: Draft -> Planned -> Preparation -> Ready -> Ongoing -> Completed,
# Cancelled reachable from any non-final state. One step back is allowed before Ongoing.
EVENT_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("planned", "cancelled"),
    "planned": ("preparation", "draft", "cancelled"),
    "preparation": ("ready", "planned", "cancelled"),
    "ready": ("ongoing", "preparation", "cancelled"),
    "ongoing": ("completed", "cancelled"),
    "completed": (),
    "cancelled": (),
}


class Event(Base, Entity):
    __tablename__ = "events"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"status IN {EVENT_STATUSES}", name="status"),
        CheckConstraint("end_at >= start_at", name="dates"),
        Index("ix_events_start_at", "start_at"),
        Index("ix_events_status", "status"),
    )
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    event_type_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("event_types.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(Text)
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id", ondelete="SET NULL"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    venue: Mapped[str | None] = mapped_column(String(200))
    start_at: Mapped[datetime] = mapped_column()
    end_at: Mapped[datetime] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="draft")
    pic_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    expected_visitors: Mapped[int | None] = mapped_column()
    budget_approved: Mapped[bool] = mapped_column(Boolean, default=False)
    cancel_reason: Mapped[str | None] = mapped_column(Text)
    # Blueprint §5.1: manager reviews and closes the event after evaluation; §4.2: archive.
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column()
    review_note: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(index=True)

    event_type: Mapped[EventType | None] = relationship(lazy="joined")
    pic: Mapped[User | None] = relationship(lazy="joined", foreign_keys=[pic_user_id])


class EventTeamMember(Base, Entity):
    __tablename__ = "event_team_members"
    __audited__ = True
    __table_args__ = (UniqueConstraint("event_id", "user_id"),)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role_in_event: Mapped[str] = mapped_column(String(80), default="Anggota")
    user: Mapped[User] = relationship(lazy="joined", foreign_keys=[user_id])


class EventBudgetItem(Base, Entity):
    __tablename__ = "event_budget_items"
    __audited__ = True
    __table_args__ = (CheckConstraint("planned_amount >= 0 AND actual_amount >= 0", name="amounts"),)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(255))
    planned_amount: Mapped[Decimal] = mapped_column(default=0)
    actual_amount: Mapped[Decimal] = mapped_column(default=0)
    notes: Mapped[str | None] = mapped_column(Text)


class EventInventoryRequirement(Base, Entity):
    __tablename__ = "event_inventory_requirements"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("event_id", "item_id"),
        CheckConstraint("quantity > 0", name="qty"),
    )
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"))
    quantity: Mapped[Decimal] = mapped_column()
    notes: Mapped[str | None] = mapped_column(Text)


class EventChecklistItem(Base, Entity):
    __tablename__ = "event_checklist_items"
    __audited__ = True
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    phase: Mapped[str] = mapped_column(String(20), default="preparation")
    title: Mapped[str] = mapped_column(String(200))
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    due_at: Mapped[datetime | None] = mapped_column()
    is_done: Mapped[bool] = mapped_column(Boolean, default=False)
    done_at: Mapped[datetime | None] = mapped_column()
    done_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    sort_order: Mapped[int] = mapped_column(default=0)


class EventEvaluation(Base, Entity):
    __tablename__ = "event_evaluations"
    __audited__ = True
    __table_args__ = (CheckConstraint("rating BETWEEN 1 AND 5", name="rating"),)
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), unique=True)
    rating: Mapped[int] = mapped_column()
    actual_visitors: Mapped[int | None] = mapped_column()
    summary: Mapped[str] = mapped_column(Text)
    went_well: Mapped[str | None] = mapped_column(Text)
    issues: Mapped[str | None] = mapped_column(Text)
    improvements: Mapped[str | None] = mapped_column(Text)


class EventStatusHistory(Base, UUIDPk):
    __tablename__ = "event_status_history"
    event_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    changed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column()
    note: Mapped[str | None] = mapped_column(Text)
