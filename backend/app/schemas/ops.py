import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.common import ORM, Ref


# ---- operational reports ---------------------------------------------------------
class IssueIn(BaseModel):
    description: str = Field(min_length=1)
    severity: str = Field("low", pattern="^(low|medium|high|critical)$")
    follow_up_action: str | None = None
    follow_up_user_id: uuid.UUID | None = None


class IssueUpdate(BaseModel):
    description: str | None = None
    severity: str | None = Field(None, pattern="^(low|medium|high|critical)$")
    follow_up_action: str | None = None
    follow_up_user_id: uuid.UUID | None = None
    status: str | None = Field(None, pattern="^(open|in_progress|resolved)$")


class IssueOut(ORM):
    id: uuid.UUID
    report_id: uuid.UUID
    description: str
    severity: str
    follow_up_action: str | None
    follow_up_user_id: uuid.UUID | None
    status: str
    resolved_at: datetime | None
    maintenance_ticket_id: uuid.UUID | None
    task_id: uuid.UUID | None = None
    created_at: datetime
    created_by: uuid.UUID | None


class ReportIn(BaseModel):
    report_date: date
    zone_id: uuid.UUID
    department_id: uuid.UUID | None = None
    follow_up_required: bool = False
    shift: str = Field("full_day", pattern="^(morning|afternoon|evening|full_day)$")
    condition: str = Field("normal", pattern="^(normal|minor_issue|major_issue|closed)$")
    visitor_count: int | None = Field(None, ge=0)
    staff_on_duty: int | None = Field(None, ge=0)
    summary: str = Field(min_length=1)
    notes: str | None = None
    issues: list[IssueIn] = []


class ReportUpdate(BaseModel):
    condition: str | None = Field(None, pattern="^(normal|minor_issue|major_issue|closed)$")
    visitor_count: int | None = Field(None, ge=0)
    staff_on_duty: int | None = Field(None, ge=0)
    summary: str | None = Field(None, min_length=1)
    notes: str | None = None
    department_id: uuid.UUID | None = None
    follow_up_required: bool | None = None


class IssueTaskIn(BaseModel):
    title: str | None = Field(None, max_length=200)
    assignee_ids: list[uuid.UUID] = []
    due_at: datetime | None = None
    priority_id: uuid.UUID | None = None


class ReviewIn(BaseModel):
    note: str | None = None


class ReportOut(ORM):
    id: uuid.UUID
    report_date: date
    zone_id: uuid.UUID
    zone_name: str | None = None
    department_id: uuid.UUID | None = None
    follow_up_required: bool = False
    shift: str
    condition: str
    visitor_count: int | None
    staff_on_duty: int | None
    summary: str
    notes: str | None
    status: str
    submitted_at: datetime | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None
    issues: list[IssueOut]
    created_at: datetime
    created_by: uuid.UUID | None
    created_by_name: str | None = None
    updated_at: datetime
    updated_by: uuid.UUID | None


# ---- maintenance ------------------------------------------------------------------
class AssetRef(ORM):
    id: uuid.UUID
    asset_tag: str
    name: str
    status: str


class TicketIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    asset_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    severity: str = Field("medium", pattern="^(low|medium|high|critical)$")
    priority_id: uuid.UUID | None = None
    asset_out_of_service: bool = False


class TicketUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    severity: str | None = Field(None, pattern="^(low|medium|high|critical)$")
    priority_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None


class AssignIn(BaseModel):
    technician_id: uuid.UUID
    note: str | None = None


class TicketTransitionIn(BaseModel):
    to_status: str
    note: str | None = None
    resolution: str | None = None


class TicketOut(ORM):
    id: uuid.UUID
    code: str
    title: str
    description: str
    asset: AssetRef | None
    asset_id: uuid.UUID | None
    zone_id: uuid.UUID | None
    severity: str
    priority_id: uuid.UUID | None
    status: str
    technician_id: uuid.UUID | None
    technician_name: str | None = None
    reported_at: datetime
    resolved_at: datetime | None
    resolution: str | None
    verified_by: uuid.UUID | None = None
    verified_at: datetime | None = None
    verifier_name: str | None = None
    asset_out_of_service: bool
    created_at: datetime
    created_by: uuid.UUID | None
    reporter_name: str | None = None
    updated_at: datetime
    updated_by: uuid.UUID | None


class MaterialIn(BaseModel):
    item_id: uuid.UUID
    location_id: uuid.UUID
    quantity: Decimal = Field(gt=0)


class MaterialOut(ORM):
    id: uuid.UUID
    item_id: uuid.UUID
    item: Ref
    location_id: uuid.UUID
    quantity: Decimal
    stock_transaction_id: uuid.UUID | None


class WorkOrderIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    wo_type: str = Field("corrective", pattern="^(corrective|preventive)$")
    ticket_id: uuid.UUID | None = None
    asset_id: uuid.UUID | None = None
    instructions: str | None = None
    technician_id: uuid.UUID | None = None
    scheduled_date: date | None = None


class WorkOrderUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    instructions: str | None = None
    technician_id: uuid.UUID | None = None
    scheduled_date: date | None = None


class CompleteIn(BaseModel):
    findings: str | None = None
    actions_taken: str = Field(min_length=1)
    labor_hours: Decimal | None = Field(None, ge=0)


class WorkOrderOut(ORM):
    id: uuid.UUID
    code: str
    wo_type: str
    ticket_id: uuid.UUID | None
    schedule_id: uuid.UUID | None
    asset: AssetRef | None
    asset_id: uuid.UUID | None
    title: str
    instructions: str | None
    technician_id: uuid.UUID | None
    technician_name: str | None = None
    status: str
    scheduled_date: date | None
    started_at: datetime | None
    completed_at: datetime | None
    labor_hours: Decimal | None
    findings: str | None
    actions_taken: str | None
    materials: list[MaterialOut]
    created_at: datetime
    created_by: uuid.UUID | None


class ScheduleIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    asset_id: uuid.UUID
    description: str | None = None
    frequency_days: int = Field(gt=0, le=3650)
    next_due_date: date
    technician_id: uuid.UUID | None = None
    is_active: bool = True


class ScheduleOut(ORM):
    id: uuid.UUID
    title: str
    asset: AssetRef
    asset_id: uuid.UUID
    description: str | None
    frequency_days: int
    next_due_date: date
    last_done_date: date | None
    technician_id: uuid.UUID | None
    is_active: bool
    created_at: datetime
    created_by: uuid.UUID | None
