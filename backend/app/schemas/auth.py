import uuid

from pydantic import BaseModel, Field

from app.schemas.common import ORM, Ref


class LoginIn(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=200)


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class RoleBrief(ORM):
    id: uuid.UUID
    code: str
    name: str
    data_scope: str


class MeOut(ORM):
    id: uuid.UUID
    employee_code: str
    full_name: str
    email: str
    phone: str | None
    role: RoleBrief
    department: Ref | None
    position: Ref | None
    zones: list[Ref]
    permissions: list[str]
    must_change_password: bool
