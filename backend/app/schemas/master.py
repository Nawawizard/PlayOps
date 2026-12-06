import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORM

Code = Field(min_length=1, max_length=20, pattern=r"^[A-Za-z0-9_\-\.]+$")
Name = Field(min_length=1, max_length=120)


class _Out(ORM):
    id: uuid.UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime
    created_by: uuid.UUID | None
    updated_by: uuid.UUID | None


# ---- Department
class DepartmentIn(BaseModel):
    code: str = Code
    name: str = Name
    description: str | None = None
    head_user_id: uuid.UUID | None = None
    is_active: bool = True


class DepartmentOut(_Out):
    code: str
    name: str
    description: str | None
    head_user_id: uuid.UUID | None


# ---- Position
class PositionIn(BaseModel):
    code: str = Code
    name: str = Name
    department_id: uuid.UUID | None = None
    level: int = 0
    is_active: bool = True


class PositionOut(_Out):
    code: str
    name: str
    department_id: uuid.UUID | None
    level: int


# ---- Zone
class ZoneIn(BaseModel):
    code: str = Code
    name: str = Name
    description: str | None = None
    supervisor_user_id: uuid.UUID | None = None
    is_active: bool = True


class ZoneOut(_Out):
    code: str
    name: str
    description: str | None
    supervisor_user_id: uuid.UUID | None


# ---- Simple code/name/description masters
class SimpleIn(BaseModel):
    code: str = Code
    name: str = Name
    description: str | None = None
    is_active: bool = True


class SimpleOut(_Out):
    code: str
    name: str
    description: str | None


class UnitIn(BaseModel):
    code: str = Code
    name: str = Field(min_length=1, max_length=60)
    is_active: bool = True


class UnitOut(_Out):
    code: str
    name: str


class StorageLocationIn(BaseModel):
    code: str = Code
    name: str = Name
    zone_id: uuid.UUID | None = None
    description: str | None = None
    is_active: bool = True


class StorageLocationOut(_Out):
    code: str
    name: str
    zone_id: uuid.UUID | None
    description: str | None


class PriorityIn(BaseModel):
    code: str = Code
    name: str = Field(min_length=1, max_length=60)
    level: int = Field(0, ge=0, le=100)
    color: str = Field("#64748b", pattern=r"^#[0-9a-fA-F]{6}$")
    is_active: bool = True


class PriorityOut(_Out):
    code: str
    name: str
    level: int
    color: str


class StatusIn(BaseModel):
    module: str = Field(pattern="^(task|event|maintenance|work_order|operational_report)$")
    code: str = Field(min_length=1, max_length=30, pattern=r"^[a-z0-9_]+$")
    name: str = Field(min_length=1, max_length=60)
    category: str = Field(pattern="^(open|in_progress|on_hold|done|cancelled)$")
    color: str = Field("#64748b", pattern=r"^#[0-9a-fA-F]{6}$")
    sort_order: int = 0
    is_default: bool = False
    is_active: bool = True


class StatusOut(_Out):
    module: str
    code: str
    name: str
    category: str
    color: str
    sort_order: int
    is_default: bool
    is_system: bool
