"""Configurable master data. Every table here is managed through the Settings UI."""

import uuid

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Entity

STATUS_MODULES = ("task", "event", "maintenance", "work_order", "operational_report")
STATUS_CATEGORIES = ("open", "in_progress", "on_hold", "done", "cancelled")


class ItemCategory(Base, Entity):
    __tablename__ = "item_categories"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Unit(Base, Entity):
    __tablename__ = "units"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(60))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class StorageLocation(Base, Entity):
    __tablename__ = "storage_locations"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id", ondelete="SET NULL"))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class EventType(Base, Entity):
    __tablename__ = "event_types"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class TaskType(Base, Entity):
    __tablename__ = "task_types"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Priority(Base, Entity):
    __tablename__ = "priorities"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    level: Mapped[int] = mapped_column(default=0)  # higher = more urgent
    color: Mapped[str] = mapped_column(String(20), default="#64748b")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class StatusDefinition(Base, Entity):
    """Status labels per module. `category` drives business logic, so custom
    statuses can be added in the UI without code changes. For modules with a
    fixed workflow (event, maintenance, work_order, operational_report) the
    system statuses are seeded with is_system=True: their label/colour/order can
    be changed but not their code or category."""

    __tablename__ = "status_definitions"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("module", "code"),
        CheckConstraint(f"module IN {STATUS_MODULES}", name="module"),
        CheckConstraint(f"category IN {STATUS_CATEGORIES}", name="category"),
    )
    module: Mapped[str] = mapped_column(String(30))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(60))
    category: Mapped[str] = mapped_column(String(20))
    color: Mapped[str] = mapped_column(String(20), default="#64748b")
    sort_order: Mapped[int] = mapped_column(default=0)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
