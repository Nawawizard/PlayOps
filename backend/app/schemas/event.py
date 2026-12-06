import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORM, UserRef


class EventTypeRef(ORM):
    id: uuid.UUID
    name: str


class EventOut(ORM):
    id: uuid.UUID
    code: str
    name: str
    event_type: EventTypeRef | None
    event_type_id: uuid.UUID | None
    description: str | None
    zone_id: uuid.UUID | None
    department_id: uuid.UUID | None
    venue: str | None
    start_at: datetime
    end_at: datetime
    status: str
    pic: UserRef | None
    pic_user_id: uuid.UUID | None
    expected_visitors: int | None
    budget_approved: bool
    cancel_reason: str | None
    created_at: datetime
    created_by: uuid.UUID | None
    updated_at: datetime
    updated_by: uuid.UUID | None
    reviewed_by: uuid.UUID | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    archived_at: datetime | None = None
    can_manage: bool = False
    pending_approval: str | None = None


class EventIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    event_type_id: uuid.UUID | None = None
    description: str | None = None
    zone_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    venue: str | None = None
    start_at: datetime
    end_at: datetime
    pic_user_id: uuid.UUID | None = None
    expected_visitors: int | None = Field(None, ge=0)

    @model_validator(mode="after")
    def dates(self) -> "EventIn":
        if self.end_at < self.start_at:
            raise ValueError("Tanggal selesai harus setelah tanggal mulai")
        return self


class EventUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    event_type_id: uuid.UUID | None = None
    description: str | None = None
    zone_id: uuid.UUID | None = None
    department_id: uuid.UUID | None = None
    venue: str | None = None
    start_at: datetime | None = None
    end_at: datetime | None = None
    pic_user_id: uuid.UUID | None = None
    expected_visitors: int | None = Field(None, ge=0)


class EventReviewIn(BaseModel):
    note: str = Field(min_length=1)


class TransitionIn(BaseModel):
    to_status: str
    note: str | None = None


class TeamMemberIn(BaseModel):
    user_id: uuid.UUID
    role_in_event: str = Field("Anggota", max_length=80)


class TeamMemberOut(ORM):
    id: uuid.UUID
    user: UserRef
    role_in_event: str


class BudgetItemIn(BaseModel):
    category: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=255)
    planned_amount: Decimal = Field(ge=0)
    actual_amount: Decimal = Field(Decimal(0), ge=0)
    notes: str | None = None


class BudgetItemOut(ORM):
    id: uuid.UUID
    category: str
    description: str
    planned_amount: Decimal
    actual_amount: Decimal
    notes: str | None
    updated_by: uuid.UUID | None
    updated_at: datetime


class BudgetOut(BaseModel):
    items: list[BudgetItemOut]
    total_planned: Decimal
    total_actual: Decimal
    approved: bool
    pending_approval: bool


class RequirementIn(BaseModel):
    item_id: uuid.UUID
    quantity: Decimal = Field(gt=0)
    notes: str | None = None


class ReservationOut(ORM):
    id: uuid.UUID
    location_id: uuid.UUID
    quantity: Decimal
    status: str


class RequirementOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    item_name: str
    item_sku: str
    unit: str
    quantity: Decimal
    reserved: Decimal
    issued: Decimal
    available_total: Decimal
    notes: str | None
    reservations: list[ReservationOut]


class ReserveIn(BaseModel):
    location_id: uuid.UUID
    quantity: Decimal = Field(gt=0)


class ChecklistIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    phase: str = Field("preparation", pattern="^(preparation|execution|closing)$")
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None


class ChecklistUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    phase: str | None = Field(None, pattern="^(preparation|execution|closing)$")
    assignee_id: uuid.UUID | None = None
    due_at: datetime | None = None
    is_done: bool | None = None


class ChecklistOut(ORM):
    id: uuid.UUID
    phase: str
    title: str
    assignee_id: uuid.UUID | None
    due_at: datetime | None
    is_done: bool
    done_at: datetime | None
    done_by: uuid.UUID | None
    sort_order: int


class EvaluationIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    actual_visitors: int | None = Field(None, ge=0)
    summary: str = Field(min_length=1)
    went_well: str | None = None
    issues: str | None = None
    improvements: str | None = None


class EvaluationOut(ORM):
    id: uuid.UUID
    rating: int
    actual_visitors: int | None
    summary: str
    went_well: str | None
    issues: str | None
    improvements: str | None
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class EventStatusHistoryOut(ORM):
    id: uuid.UUID
    from_status: str | None
    to_status: str
    changed_by: uuid.UUID | None
    changed_by_name: str | None = None
    changed_at: datetime
    note: str | None
