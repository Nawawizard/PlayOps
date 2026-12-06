import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORM, Ref


class UserLookup(ORM):
    id: uuid.UUID
    employee_code: str
    full_name: str
    department_id: uuid.UUID | None
    position_id: uuid.UUID | None
    status: str


class RoleRef(ORM):
    id: uuid.UUID
    code: str
    name: str


class UserOut(ORM):
    id: uuid.UUID
    employee_code: str
    full_name: str
    email: str
    phone: str | None
    status: str
    join_date: datetime | None
    last_login_at: datetime | None
    department: Ref | None
    position: Ref | None
    role: RoleRef
    zones: list[Ref]
    created_at: datetime
    created_by: uuid.UUID | None
    updated_at: datetime
    updated_by: uuid.UUID | None


class UserCreate(BaseModel):
    employee_code: str = Field(min_length=1, max_length=30)
    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr
    phone: str | None = None
    department_id: uuid.UUID | None = None
    position_id: uuid.UUID | None = None
    role_id: uuid.UUID
    zone_ids: list[uuid.UUID] = []
    join_date: datetime | None = None
    password: str = Field(min_length=10, max_length=200)


class UserUpdate(BaseModel):
    employee_code: str | None = Field(None, min_length=1, max_length=30)
    full_name: str | None = Field(None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = None
    department_id: uuid.UUID | None = None
    position_id: uuid.UUID | None = None
    role_id: uuid.UUID | None = None
    zone_ids: list[uuid.UUID] | None = None
    join_date: datetime | None = None


class UserStatusIn(BaseModel):
    status: str = Field(pattern="^(active|inactive|suspended)$")
    reason: str = Field(min_length=3)


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=10, max_length=200)


class PermissionOut(ORM):
    id: uuid.UUID
    code: str
    module: str
    description: str


class RoleOut(ORM):
    id: uuid.UUID
    code: str
    name: str
    description: str | None
    data_scope: str
    is_system: bool
    permissions: list[PermissionOut]


class RoleIn(BaseModel):
    code: str = Field(min_length=2, max_length=40, pattern="^[a-z0-9_]+$")
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    data_scope: str = Field(pattern="^(all|department|zone|own)$")
    permission_codes: list[str] = []


class RoleUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = None
    data_scope: str | None = Field(None, pattern="^(all|department|zone|own)$")
    permission_codes: list[str] | None = None


class SessionOut(ORM):
    id: uuid.UUID
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    ip_address: str | None
    user_agent: str | None
