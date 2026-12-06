import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity, UUIDPk
from app.models.master import ItemCategory, StorageLocation, Unit

ITEM_TYPES = ("consumable", "asset")
TXN_TYPES = ("in", "out", "transfer", "adjustment", "opname")
TXN_STATUSES = ("draft", "pending_approval", "posted", "rejected", "cancelled")
RESERVATION_STATUSES = ("active", "released", "consumed")
ASSET_STATUSES = ("operational", "maintenance", "broken", "retired")
ASSET_CONDITIONS = ("good", "fair", "poor", "damaged")
OPNAME_STATUSES = ("draft", "submitted", "approved", "rejected")

Qty = Numeric(14, 3)


class Item(Base, Entity):
    __tablename__ = "items"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"item_type IN {ITEM_TYPES}", name="item_type"),
        CheckConstraint("min_stock >= 0", name="min_stock"),
    )
    sku: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("item_categories.id", ondelete="SET NULL"))
    unit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("units.id", ondelete="RESTRICT"))
    item_type: Mapped[str] = mapped_column(String(20), default="consumable")
    min_stock: Mapped[Decimal] = mapped_column(Qty, default=0)
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    category: Mapped[ItemCategory | None] = relationship(lazy="joined")
    unit: Mapped[Unit] = relationship(lazy="joined")


class StockBalance(Base):
    """Current quantity per item per location. Maintained ONLY by
    app.services.inventory when a transaction is posted. A database trigger
    rejects writes that do not come from the posting routine."""

    __tablename__ = "stock_balances"
    __table_args__ = (CheckConstraint("quantity >= 0", name="non_negative"),)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"), primary_key=True)
    location_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("storage_locations.id", ondelete="RESTRICT"), primary_key=True
    )
    quantity: Mapped[Decimal] = mapped_column(Qty, default=0)
    updated_at: Mapped[datetime] = mapped_column()


class StockTransaction(Base, Entity):
    __tablename__ = "stock_transactions"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"txn_type IN {TXN_TYPES}", name="txn_type"),
        CheckConstraint(f"status IN {TXN_STATUSES}", name="status"),
        Index("ix_stock_transactions_type_status", "txn_type", "status"),
    )
    code: Mapped[str] = mapped_column(String(30), unique=True)
    txn_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    txn_date: Mapped[date] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="SET NULL"))
    work_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("work_orders.id", ondelete="SET NULL", use_alter=True))
    opname_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("stock_opnames.id", ondelete="SET NULL"))
    posted_at: Mapped[datetime | None] = mapped_column()
    posted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    lines: Mapped[list["StockTransactionLine"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class StockTransactionLine(Base, UUIDPk):
    __tablename__ = "stock_transaction_lines"
    __table_args__ = (CheckConstraint("quantity <> 0", name="qty_nonzero"),)
    transaction_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stock_transactions.id", ondelete="CASCADE"), index=True
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"))
    from_location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("storage_locations.id"))
    to_location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("storage_locations.id"))
    # Positive for in/out/transfer. For adjustments the sign carries the direction.
    quantity: Mapped[Decimal] = mapped_column(Qty)
    unit_cost: Mapped[Decimal | None] = mapped_column()
    notes: Mapped[str | None] = mapped_column(String(255))

    item: Mapped["Item"] = relationship(lazy="joined")


class StockMovement(Base, UUIDPk):
    """Immutable stock ledger: one row per balance change."""

    __tablename__ = "stock_movements"
    __table_args__ = (Index("ix_stock_movements_item_loc", "item_id", "location_id", "occurred_at"),)
    transaction_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_transactions.id", ondelete="RESTRICT"))
    line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_transaction_lines.id", ondelete="RESTRICT"))
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"))
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storage_locations.id", ondelete="RESTRICT"))
    quantity_change: Mapped[Decimal] = mapped_column(Qty)
    balance_after: Mapped[Decimal] = mapped_column(Qty)
    occurred_at: Mapped[datetime] = mapped_column()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class StockReservation(Base, Entity):
    __tablename__ = "stock_reservations"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"status IN {RESERVATION_STATUSES}", name="status"),
        CheckConstraint("quantity > 0", name="qty"),
        Index("ix_stock_reservations_item_status", "item_id", "status"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"))
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storage_locations.id", ondelete="RESTRICT"))
    event_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    quantity: Mapped[Decimal] = mapped_column(Qty)
    status: Mapped[str] = mapped_column(String(20), default="active")
    notes: Mapped[str | None] = mapped_column(Text)


class Asset(Base, Entity):
    __tablename__ = "assets"
    __audited__ = True
    __table_args__ = (CheckConstraint(f"status IN {ASSET_STATUSES}", name="status"),
                      CheckConstraint(f"condition IN {ASSET_CONDITIONS}", name="condition"))
    asset_tag: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"))
    zone_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("zones.id", ondelete="SET NULL"), index=True)
    location_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("storage_locations.id", ondelete="SET NULL"))
    serial_number: Mapped[str | None] = mapped_column(String(100))
    brand: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    purchase_value: Mapped[Decimal | None] = mapped_column()
    status: Mapped[str] = mapped_column(String(20), default="operational")
    condition: Mapped[str] = mapped_column(String(20), default="good")
    custodian_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True)
    notes: Mapped[str | None] = mapped_column(Text)


class StockOpname(Base, Entity):
    __tablename__ = "stock_opnames"
    __audited__ = True
    __table_args__ = (CheckConstraint(f"status IN {OPNAME_STATUSES}", name="status"),)
    code: Mapped[str] = mapped_column(String(30), unique=True)
    location_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storage_locations.id", ondelete="RESTRICT"))
    opname_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    notes: Mapped[str | None] = mapped_column(Text)
    location: Mapped[StorageLocation] = relationship(lazy="joined")
    lines: Mapped[list["StockOpnameLine"]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class StockOpnameLine(Base, UUIDPk):
    __tablename__ = "stock_opname_lines"
    __table_args__ = (UniqueConstraint("opname_id", "item_id"), CheckConstraint("counted_qty >= 0", name="counted"))
    opname_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("stock_opnames.id", ondelete="CASCADE"), index=True)
    item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"))
    system_qty: Mapped[Decimal] = mapped_column(Qty)
    counted_qty: Mapped[Decimal] = mapped_column(Qty)
    notes: Mapped[str | None] = mapped_column(String(255))
    item: Mapped["Item"] = relationship(lazy="joined")
