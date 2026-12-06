import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class CommentIn(BaseModel):
    entity_type: str
    entity_id: uuid.UUID
    body: str = Field(min_length=1, max_length=5000)
    parent_id: uuid.UUID | None = None


class CommentUpdate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


class CommentOut(ORM):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    parent_id: uuid.UUID | None
    body: str
    is_deleted: bool
    created_at: datetime
    updated_at: datetime
    created_by: uuid.UUID | None
    author_name: str | None = None


class AttachmentOut(ORM):
    id: uuid.UUID
    entity_type: str
    entity_id: uuid.UUID
    file_name: str
    content_type: str
    size_bytes: int
    created_at: datetime
    created_by: uuid.UUID | None
    uploader_name: str | None = None


class NotificationOut(ORM):
    id: uuid.UUID
    type: str
    title: str
    body: str | None
    link: str | None
    entity_type: str | None
    entity_id: uuid.UUID | None
    created_at: datetime
    read_at: datetime | None


class AnnouncementIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    audience: str = Field("all", pattern="^(all|department|zone)$")
    department_id: uuid.UUID | None = None
    zone_id: uuid.UUID | None = None
    is_pinned: bool = False
    publish_at: datetime | None = None
    expires_at: datetime | None = None


class AnnouncementOut(ORM):
    id: uuid.UUID
    title: str
    body: str
    audience: str
    department_id: uuid.UUID | None
    zone_id: uuid.UUID | None
    is_pinned: bool
    publish_at: datetime
    expires_at: datetime | None
    created_at: datetime
    created_by: uuid.UUID | None
    author_name: str | None = None
