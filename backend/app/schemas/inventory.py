import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORM, Ref


class ItemIn(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    category_id: uuid.UUID | None = None
    unit_id: uuid.UUID
    item_type: str = Field("consumable", pattern="^(consumable|asset)$")
    min_stock: Decimal = Field(Decimal(0), ge=0)
    description: str | None = None
    is_active: bool = True


class UnitRef(ORM):
    id: uuid.UUID
    code: str
    name: str


class ItemOut(ORM):
    id: uuid.UUID
    sku: str
    name: str
    category: Ref | None
    category_id: uuid.UUID | None
    unit: UnitRef
    unit_id: uuid.UUID
    item_type: str
    min_stock: Decimal
    description: str | None
    is_active: bool
    on_hand: Decimal = Decimal(0)
    reserved: Decimal = Decimal(0)
    available: Decimal = Decimal(0)
    is_low: bool = False
    created_at: datetime
    created_by: uuid.UUID | None
    updated_at: datetime
    updated_by: uuid.UUID | None


class BalanceOut(BaseModel):
    item_id: uuid.UUID
    item_name: str
    sku: str
    unit: str
    location_id: uuid.UUID
    location_name: str
    quantity: Decimal
    reserved: Decimal
    available: Decimal
    min_stock: Decimal


class TxnLineIn(BaseModel):
    item_id: uuid.UUID
    quantity: Decimal
    from_location_id: uuid.UUID | None = None
    to_location_id: uuid.UUID | None = None
    unit_cost: Decimal | None = Field(None, ge=0)
    notes: str | None = Field(None, max_length=255)


class TxnIn(BaseModel):
    txn_type: str = Field(pattern="^(in|out|transfer|adjustment)$")
    txn_date: date | None = None
    reference: str | None = Field(None, max_length=120)
    notes: str | None = None
    reason: str | None = None
    event_id: uuid.UUID | None = None
    lines: list[TxnLineIn] = Field(min_length=1)
    post: bool = True


class TxnLineOut(ORM):
    id: uuid.UUID
    item_id: uuid.UUID
    item: Ref
    from_location_id: uuid.UUID | None
    to_location_id: uuid.UUID | None
    quantity: Decimal
    unit_cost: Decimal | None
    notes: str | None


class TxnOut(ORM):
    id: uuid.UUID
    code: str
    txn_type: str
    status: str
    txn_date: date
    reference: str | None
    notes: str | None
    reason: str | None
    event_id: uuid.UUID | None
    work_order_id: uuid.UUID | None
    opname_id: uuid.UUID | None
    posted_at: datetime | None
    posted_by: uuid.UUID | None
    lines: list[TxnLineOut]
    created_at: datetime
    created_by: uuid.UUID | None
    created_by_name: str | None = None


class MovementOut(BaseModel):
    id: uuid.UUID
    occurred_at: datetime
    transaction_id: uuid.UUID
    transaction_code: str
    txn_type: str
    item_id: uuid.UUID
    item_name: str
    location_id: uuid.UUID
    location_name: str
    quantity_change: Decimal
    balance_after: Decimal
    actor_name: str | None


class OpnameIn(BaseModel):
    location_id: uuid.UUID
    opname_date: date | None = None
    notes: str | None = None
    item_ids: list[uuid.UUID] | None = None


class OpnameCountIn(BaseModel):
    line_id: uuid.UUID
    counted_qty: Decimal = Field(ge=0)
    notes: str | None = None


class OpnameLineOut(ORM):
    id: uuid.UUID
    item_id: uuid.UUID
    item: Ref
    system_qty: Decimal
    counted_qty: Decimal
    notes: str | None


class OpnameOut(ORM):
    id: uuid.UUID
    code: str
    location_id: uuid.UUID
    location: Ref
    opname_date: date
    status: str
    notes: str | None
    lines: list[OpnameLineOut]
    created_at: datetime
    created_by: uuid.UUID | None


class AssetIn(BaseModel):
    asset_tag: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=1, max_length=200)
    item_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    location_id: uuid.UUID | None = None
    serial_number: str | None = None
    brand: str | None = None
    model: str | None = None
    purchase_date: date | None = None
    purchase_value: Decimal | None = Field(None, ge=0)
    status: str = Field("operational", pattern="^(operational|maintenance|broken|retired)$")
    condition: str = Field("good", pattern="^(good|fair|poor|damaged)$")
    custodian_user_id: uuid.UUID | None = None
    notes: str | None = None


class AssetOut(ORM):
    id: uuid.UUID
    asset_tag: str
    name: str
    item_id: uuid.UUID | None
    zone_id: uuid.UUID | None
    location_id: uuid.UUID | None
    serial_number: str | None
    brand: str | None
    model: str | None
    purchase_date: date | None
    purchase_value: Decimal | None
    status: str
    condition: str = "good"
    custodian_user_id: uuid.UUID | None = None
    custodian_name: str | None = None
    notes: str | None
    created_at: datetime
    created_by: uuid.UUID | None
    updated_at: datetime
    updated_by: uuid.UUID | None


class ReservationListOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    item_name: str
    location_id: uuid.UUID
    location_name: str
    event_id: uuid.UUID | None
    event_name: str | None
    quantity: Decimal
    status: str
    created_at: datetime
