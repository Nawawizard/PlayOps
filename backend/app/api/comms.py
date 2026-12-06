import mimetypes
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.config import get_settings
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, forbidden, not_found
from app.core.storage import get_storage
from app.models.common import (
    ATTACHMENT_ENTITIES,
    COMMENT_ENTITIES,
    Announcement,
    Attachment,
    Comment,
    Notification,
)
from app.models.org import User
from app.schemas.common import Msg, Page
from app.schemas.comms import (
    AnnouncementIn,
    AnnouncementOut,
    AttachmentOut,
    CommentIn,
    CommentOut,
    CommentUpdate,
    NotificationOut,
)
from app.services import access
from app.services.notifications import notify

router = APIRouter(tags=["communication"])

ALLOWED_TYPES = {
    "image/jpeg", "image/png", "image/webp", "image/gif", "application/pdf",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel", "application/msword", "text/plain", "text/csv",
}


def _names(db: Session, ids: set) -> dict:
    ids = {i for i in ids if i}
    return dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all()) if ids else {}


# ---- comments / discussion ----------------------------------------------------

@router.get("/comments", response_model=list[CommentOut])
def list_comments(entity_type: str, entity_id: uuid.UUID, user: User = Depends(get_current_user),
                  db: Session = Depends(get_db)) -> list[CommentOut]:
    access.ensure_entity_visible(db, user, entity_type, entity_id)
    rows = list(db.execute(select(Comment).where(Comment.entity_type == entity_type, Comment.entity_id == entity_id)
                           .order_by(Comment.created_at)).scalars())
    names = _names(db, {c.created_by for c in rows})
    return [CommentOut.model_validate(c).model_copy(update={
        "author_name": names.get(c.created_by), "body": "(komentar dihapus)" if c.is_deleted else c.body}) for c in rows]


@router.post("/comments", response_model=CommentOut, status_code=201)
def add_comment(body: CommentIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> CommentOut:
    if body.entity_type not in COMMENT_ENTITIES:
        raise bad_request("Jenis data tidak mendukung komentar")
    obj = access.ensure_entity_visible(db, user, body.entity_type, body.entity_id)
    c = Comment(id=uuid.uuid4(), entity_type=body.entity_type, entity_id=body.entity_id, body=body.body,
                parent_id=body.parent_id)
    db.add(c)
    label = getattr(obj, "code", None) or getattr(obj, "title", None) or getattr(obj, "name", "")
    path = {"task": "tasks", "event": "events", "maintenance_ticket": "maintenance/tickets",
            "work_order": "maintenance/work-orders", "operational_report": "operations"}[body.entity_type]
    notify(db, access.entity_watchers(db, body.entity_type, obj), "comment", f"Komentar baru pada {label}",
           body=f"{user.full_name}: {body.body[:140]}", link=f"/{path}/{body.entity_id}",
           entity_type=body.entity_type, entity_id=body.entity_id, exclude=user.id)
    db.commit()
    return CommentOut.model_validate(c).model_copy(update={"author_name": user.full_name})


@router.patch("/comments/{comment_id}", response_model=CommentOut)
def edit_comment(comment_id: uuid.UUID, body: CommentUpdate, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)) -> CommentOut:
    c = db.get(Comment, comment_id)
    if c is None or c.is_deleted:
        raise not_found("Komentar")
    if c.created_by != user.id:
        raise forbidden("Hanya penulis yang dapat mengubah komentar")
    c.body = body.body
    db.commit()
    return CommentOut.model_validate(c).model_copy(update={"author_name": user.full_name})


@router.delete("/comments/{comment_id}", response_model=Msg)
def delete_comment(comment_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Msg:
    c = db.get(Comment, comment_id)
    if c is None:
        raise not_found("Komentar")
    if c.created_by != user.id and user.role.data_scope != "all":
        raise forbidden()
    c.is_deleted = True  # soft delete: the text stays in the audit log
    db.commit()
    return Msg(message="Komentar dihapus")


# ---- attachments ------------------------------------------------------------------

@router.get("/attachments", response_model=list[AttachmentOut])
def list_attachments(entity_type: str, entity_id: uuid.UUID, user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> list[AttachmentOut]:
    access.ensure_entity_visible(db, user, entity_type, entity_id)
    rows = list(db.execute(select(Attachment).where(Attachment.entity_type == entity_type,
                                                    Attachment.entity_id == entity_id,
                                                    Attachment.is_deleted.is_(False))
                           .order_by(Attachment.created_at)).scalars())
    names = _names(db, {a.created_by for a in rows})
    return [AttachmentOut.model_validate(a).model_copy(update={"uploader_name": names.get(a.created_by)}) for a in rows]


@router.post("/attachments", response_model=AttachmentOut, status_code=201)
def upload(entity_type: str = Form(...), entity_id: uuid.UUID = Form(...), file: UploadFile = File(...),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> AttachmentOut:
    if entity_type not in ATTACHMENT_ENTITIES:
        raise bad_request("Jenis data tidak mendukung lampiran")
    access.ensure_entity_visible(db, user, entity_type, entity_id)
    ctype = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
    if ctype not in ALLOWED_TYPES:
        raise bad_request("Tipe file tidak diizinkan (gambar, PDF, dokumen Office, teks)")
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    if size == 0 or size > max_bytes:
        raise bad_request(f"Ukuran file harus antara 1 byte dan {get_settings().max_upload_mb} MB")
    name = (file.filename or "file").replace("/", "_").replace("\\", "_")[-200:]
    key = f"{entity_type}/{entity_id}/{uuid.uuid4().hex}"
    get_storage().save(key, file.file, ctype)
    a = Attachment(id=uuid.uuid4(), entity_type=entity_type, entity_id=entity_id, file_name=name,
                   content_type=ctype, size_bytes=size, storage_key=key)
    db.add(a)
    db.commit()
    return AttachmentOut.model_validate(a).model_copy(update={"uploader_name": user.full_name})


@router.get("/attachments/{attachment_id}/download")
def download(attachment_id: uuid.UUID, user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> StreamingResponse:
    a = db.get(Attachment, attachment_id)
    if a is None or a.is_deleted:
        raise not_found("Lampiran")
    access.ensure_entity_visible(db, user, a.entity_type, a.entity_id)
    fh = get_storage().open(a.storage_key)
    disp = "inline" if a.content_type.startswith("image/") or a.content_type == "application/pdf" else "attachment"
    return StreamingResponse(fh, media_type=a.content_type,
                             headers={"Content-Disposition": f'{disp}; filename="{a.file_name}"',
                                      "X-Content-Type-Options": "nosniff"})


@router.delete("/attachments/{attachment_id}", response_model=Msg)
def delete_attachment(attachment_id: uuid.UUID, user: User = Depends(get_current_user),
                      db: Session = Depends(get_db)) -> Msg:
    a = db.get(Attachment, attachment_id)
    if a is None or a.is_deleted:
        raise not_found("Lampiran")
    if a.created_by != user.id and user.role.data_scope != "all":
        raise forbidden()
    a.is_deleted = True  # file kept for audit; removed by retention policy
    db.commit()
    return Msg(message="Lampiran dihapus")


# ---- notifications ------------------------------------------------------------------

@router.get("/notifications", response_model=Page[NotificationOut])
def my_notifications(unread: bool = False, params: PageParams = Depends(), user: User = Depends(get_current_user),
                     db: Session = Depends(get_db)) -> dict:
    stmt = select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc())
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    return paginate(db, stmt, params)


@router.get("/notifications/unread-count")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict[str, int]:
    n = db.execute(select(func.count()).select_from(Notification)
                   .where(Notification.user_id == user.id, Notification.read_at.is_(None))).scalar_one()
    return {"count": n}


@router.post("/notifications/{notification_id}/read", response_model=Msg)
def mark_read(notification_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Msg:
    db.execute(update(Notification).where(Notification.id == notification_id, Notification.user_id == user.id)
               .values(read_at=datetime.now(UTC)))
    db.commit()
    return Msg(message="ok")


@router.post("/notifications/read-all", response_model=Msg)
def mark_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Msg:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
               .values(read_at=datetime.now(UTC)))
    db.commit()
    return Msg(message="ok")


# ---- announcements -------------------------------------------------------------------

def _visible_announcements(user: User):  # type: ignore[no-untyped-def]
    now = datetime.now(UTC)
    conds = [Announcement.audience == "all"]
    if user.department_id:
        conds.append((Announcement.audience == "department") & (Announcement.department_id == user.department_id))
    if user.zone_ids:
        conds.append((Announcement.audience == "zone") & (Announcement.zone_id.in_(user.zone_ids)))
    stmt = select(Announcement).where(Announcement.publish_at <= now,
                                      or_(Announcement.expires_at.is_(None), Announcement.expires_at > now))
    if user.role.data_scope != "all":
        stmt = stmt.where(or_(*conds, Announcement.created_by == user.id))
    return stmt


@router.get("/announcements", response_model=Page[AnnouncementOut])
def list_announcements(include_scheduled: bool = False, params: PageParams = Depends(),
                       user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if include_scheduled and "announcement.manage" in user.permission_codes:
        stmt = select(Announcement)
    else:
        stmt = _visible_announcements(user)
    stmt = stmt.order_by(Announcement.is_pinned.desc(), Announcement.publish_at.desc())
    page = paginate(db, stmt, params)
    names = _names(db, {a.created_by for a in page["items"]})
    page["items"] = [AnnouncementOut.model_validate(a).model_copy(update={"author_name": names.get(a.created_by)})
                     for a in page["items"]]
    return page


def _audience_users(db: Session, a: Announcement) -> list[uuid.UUID]:
    from app.models.org import user_zones
    stmt = select(User.id).where(User.status == "active")
    if a.audience == "department":
        stmt = stmt.where(User.department_id == a.department_id)
    elif a.audience == "zone":
        stmt = stmt.where(User.id.in_(select(user_zones.c.user_id).where(user_zones.c.zone_id == a.zone_id)))
    return list(db.execute(stmt).scalars())


def _validate(body: AnnouncementIn) -> dict:
    if body.audience == "department" and not body.department_id:
        raise bad_request("Pilih departemen untuk pengumuman departemen")
    if body.audience == "zone" and not body.zone_id:
        raise bad_request("Pilih zona untuk pengumuman zona")
    data = body.model_dump()
    data["publish_at"] = data["publish_at"] or datetime.now(UTC)
    return data


@router.post("/announcements", response_model=AnnouncementOut, status_code=201)
def create_announcement(body: AnnouncementIn, user: User = Depends(require("announcement.manage")),
                        db: Session = Depends(get_db)) -> AnnouncementOut:
    a = Announcement(id=uuid.uuid4(), **_validate(body))
    db.add(a)
    db.flush()
    notify(db, _audience_users(db, a), "announcement", f"Pengumuman: {a.title}", body=a.body[:200],
           link="/announcements", entity_type="announcement", entity_id=a.id, exclude=user.id)
    db.commit()
    return AnnouncementOut.model_validate(a).model_copy(update={"author_name": user.full_name})


@router.put("/announcements/{announcement_id}", response_model=AnnouncementOut)
def update_announcement(announcement_id: uuid.UUID, body: AnnouncementIn,
                        user: User = Depends(require("announcement.manage")), db: Session = Depends(get_db)) -> AnnouncementOut:
    a = db.get(Announcement, announcement_id)
    if a is None:
        raise not_found("Pengumuman")
    for k, v in _validate(body).items():
        setattr(a, k, v)
    db.commit()
    return AnnouncementOut.model_validate(a)


@router.delete("/announcements/{announcement_id}", response_model=Msg)
def delete_announcement(announcement_id: uuid.UUID, user: User = Depends(require("announcement.manage")),
                        db: Session = Depends(get_db)) -> Msg:
    a = db.get(Announcement, announcement_id)
    if a is None:
        raise not_found("Pengumuman")
    db.delete(a)
    db.commit()
    return Msg(message="Pengumuman dihapus")
