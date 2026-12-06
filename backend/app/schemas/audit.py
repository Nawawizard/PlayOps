import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.schemas.common import ORM


class AuditLogOut(ORM):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    actor_name: str | None = None
    action: str
    entity_type: str
    entity_id: str | None
    before_json: dict[str, Any] | list[Any] | None
    after_json: dict[str, Any] | list[Any] | None
    reason: str | None
    approval_status: str | None
    ip_address: str | None
    request_id: str | None = None
    occurred_at: datetime


class ApprovalOut(ORM):
    id: uuid.UUID
    request_type: str
    entity_type: str
    entity_id: uuid.UUID
    title: str
    payload: dict[str, Any] | None
    status: str
    requested_by: uuid.UUID | None
    requested_by_name: str | None = None
    decided_by: uuid.UUID | None
    decided_by_name: str | None = None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime


class DecisionIn(BaseModel):
    approve: bool
    note: str | None = None
