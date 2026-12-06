"""Cross-module building blocks: comments/discussions, attachments, notifications,
announcements and document numbering."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Entity, UUIDPk  # noqa: F401

COMMENT_ENTITIES = ("task", "event", "maintenance_ticket", "operational_report", "work_order")
ATTACHMENT_ENTITIES = (
    "task", "event", "maintenance_ticket", "operational_report", "work_order",
    "announcement", "stock_transaction", "asset", "event_evaluation",
)
ANNOUNCEMENT_AUDIENCES = ("all", "department", "zone")


class Comment(Base, Entity):
    __tablename__ = "comments"
    __audited__ = True
    __table_args__ = (
        Index("ix_comments_entity", "entity_type", "entity_id"),
        CheckConstraint(f"entity_type IN {COMMENT_ENTITIES}", name="entity_type"),
    )
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID] = mapped_column()
    parent_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class Attachment(Base, Entity):
    __tablename__ = "attachments"
    __audited__ = True
    __table_args__ = (
        Index("ix_attachments_entity", "entity_type", "entity_id"),
        CheckConstraint(f"entity_type IN {ATTACHMENT_ENTITIES}", name="entity_type"),
    )
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID] = mapped_column()
    file_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(120))
    size_bytes: Mapped[int] = mapped_column()
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)


class Notification(Base, UUIDPk):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_unread", "user_id", "read_at"),)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(255))
    entity_type: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column()
    read_at: Mapped[datetime | None] = mapped_column()


class Announcement(Base, Entity):
    __tablename__ = "announcements"
    __audited__ = True
    __table_args__ = (CheckConstraint(f"audience IN {ANNOUNCEMENT_AUDIENCES}", name="audience"),)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    audience: Mapped[str] = mapped_column(String(20), default="all")
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="CASCADE"))
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id", ondelete="CASCADE"))
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    publish_at: Mapped[datetime] = mapped_column()
    expires_at: Mapped[datetime | None] = mapped_column()


class DocumentCounter(Base):
    """Gap-free per-prefix/per-year numbering (EVT-2026-0001 ...). Rows are locked
    with SELECT ... FOR UPDATE so concurrent users never get duplicate numbers."""

    __tablename__ = "document_counters"
    prefix: Mapped[str] = mapped_column(String(10), primary_key=True)
    year: Mapped[int] = mapped_column(primary_key=True)
    last_value: Mapped[int] = mapped_column(default=0)


