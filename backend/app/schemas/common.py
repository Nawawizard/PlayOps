import uuid
from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Stamps(ORM):
    created_at: datetime
    updated_at: datetime
    created_by: uuid.UUID | None = None
    updated_by: uuid.UUID | None = None


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int


class Ref(ORM):
    id: uuid.UUID
    name: str


class UserRef(ORM):
    id: uuid.UUID
    full_name: str
    employee_code: str


class Msg(BaseModel):
    message: str


class ReasonIn(BaseModel):
    reason: str | None = None
