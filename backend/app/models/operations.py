import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity

REPORT_STATUSES = ("draft", "submitted", "reviewed")
CONDITIONS = ("normal", "minor_issue", "major_issue", "closed")
SHIFTS = ("morning", "afternoon", "evening", "full_day")
SEVERITIES = ("low", "medium", "high", "critical")
ISSUE_STATUSES = ("open", "in_progress", "resolved")


class OperationalReport(Base, Entity):
    __tablename__ = "operational_reports"
    __audited__ = True
    __table_args__ = (
        UniqueConstraint("report_date", "zone_id", "shift"),
        CheckConstraint(f"status IN {REPORT_STATUSES}", name="status"),
        CheckConstraint(f"condition IN {CONDITIONS}", name="condition"),
        CheckConstraint(f"shift IN {SHIFTS}", name="shift"),
        Index("ix_operational_reports_date", "report_date"),
    )
    report_date: Mapped[date] = mapped_column(Date)
    zone_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("zones.id", ondelete="RESTRICT"))
    shift: Mapped[str] = mapped_column(String(20), default="full_day")
    condition: Mapped[str] = mapped_column(String(20), default="normal")
    visitor_count: Mapped[int | None] = mapped_column()
    staff_on_duty: Mapped[int | None] = mapped_column()
    summary: Mapped[str] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    submitted_at: Mapped[datetime | None] = mapped_column()
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column()
    review_note: Mapped[str | None] = mapped_column(Text)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"), index=True)
    follow_up_required: Mapped[bool] = mapped_column(Boolean, default=False)

    issues: Mapped[list["OperationalIssue"]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="OperationalIssue.created_at"
    )


class OperationalIssue(Base, Entity):
    """Kendala + tindak lanjut recorded in a daily report."""

    __tablename__ = "operational_issues"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"severity IN {SEVERITIES}", name="severity"),
        CheckConstraint(f"status IN {ISSUE_STATUSES}", name="status"),
    )
    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("operational_reports.id", ondelete="CASCADE"), index=True)
    description: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20), default="low")
    follow_up_action: Mapped[str | None] = mapped_column(Text)
    follow_up_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="open")
    resolved_at: Mapped[datetime | None] = mapped_column()
    maintenance_ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("maintenance_tickets.id", ondelete="SET NULL")
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("tasks.id", ondelete="SET NULL"))
