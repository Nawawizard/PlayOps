import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity
from app.models.inventory import Asset, Item

# Blueprint §4.6: Reported, Assigned, In Progress, Waiting for Parts, Resolved, Verified, Closed (+ Cancelled)
TICKET_STATUSES = ("open", "assigned", "in_progress", "waiting_parts", "resolved", "verified", "closed", "cancelled")
TICKET_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "open": ("assigned", "cancelled"),
    "assigned": ("in_progress", "open", "cancelled"),
    "in_progress": ("waiting_parts", "resolved"),
    "waiting_parts": ("in_progress", "cancelled"),
    "resolved": ("verified", "in_progress"),   # verification passes, or is sent back for rework
    "verified": ("closed",),
    "closed": (),
    "cancelled": (),
}
# A ticket stops counting as "open" once the repair has been verified (Blueprint §5.4).
TICKET_FINISHED = ("verified", "closed", "cancelled")
WO_STATUSES = ("planned", "in_progress", "completed", "cancelled")
WO_TYPES = ("corrective", "preventive")
SEVERITIES = ("low", "medium", "high", "critical")


class MaintenanceTicket(Base, Entity):
    """Laporan kerusakan. reported_by == created_by (the logged-in reporter)."""

    __tablename__ = "maintenance_tickets"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"status IN {TICKET_STATUSES}", name="status"),
        CheckConstraint(f"severity IN {SEVERITIES}", name="severity"),
        Index("ix_maintenance_tickets_status", "status"),
    )
    code: Mapped[str] = mapped_column(String(30), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"), index=True)
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id", ondelete="SET NULL"))
    severity: Mapped[str] = mapped_column(String(20), default="medium")
    priority_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("priorities.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="open")
    technician_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    reported_at: Mapped[datetime] = mapped_column()
    resolved_at: Mapped[datetime | None] = mapped_column()
    resolution: Mapped[str | None] = mapped_column(Text)
    asset_out_of_service: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column()

    asset: Mapped[Asset | None] = relationship(lazy="joined")


class MaintenanceSchedule(Base, Entity):
    """Jadwal perawatan preventif."""

    __tablename__ = "maintenance_schedules"
    __audited__ = True
    __table_args__ = (CheckConstraint("frequency_days > 0", name="frequency"),)
    title: Mapped[str] = mapped_column(String(200))
    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    frequency_days: Mapped[int] = mapped_column()
    next_due_date: Mapped[date] = mapped_column(Date)
    last_done_date: Mapped[date | None] = mapped_column(Date)
    technician_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    asset: Mapped[Asset] = relationship(lazy="joined")


class WorkOrder(Base, Entity):
    __tablename__ = "work_orders"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"status IN {WO_STATUSES}", name="status"),
        CheckConstraint(f"wo_type IN {WO_TYPES}", name="wo_type"),
        Index("ix_work_orders_status", "status"),
    )
    code: Mapped[str] = mapped_column(String(30), unique=True)
    wo_type: Mapped[str] = mapped_column(String(20), default="corrective")
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("maintenance_tickets.id", ondelete="SET NULL"), index=True)
    schedule_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("maintenance_schedules.id", ondelete="SET NULL"))
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    instructions: Mapped[str | None] = mapped_column(Text)
    technician_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="planned")
    scheduled_date: Mapped[date | None] = mapped_column(Date)
    started_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    labor_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    findings: Mapped[str | None] = mapped_column(Text)
    actions_taken: Mapped[str | None] = mapped_column(Text)

    asset: Mapped[Asset | None] = relationship(lazy="joined")
    materials: Mapped[list["WorkOrderMaterial"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class WorkOrderMaterial(Base, Entity):
    __tablename__ = "work_order_materials"
    __audited__ = True
    __table_args__ = (CheckConstraint("quantity > 0", name="qty"),)
    work_order_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("work_orders.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"))
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storage_locations.id", ondelete="RESTRICT"))
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    stock_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("stock_transactions.id", ondelete="SET NULL")
    )
    item: Mapped[Item] = relationship(lazy="joined")
