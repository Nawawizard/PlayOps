import uuid
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import forbidden, not_found
from app.models.audit import ApprovalRequest, AuditLog
from app.models.org import User
from app.schemas.audit import ApprovalOut, AuditLogOut, DecisionIn
from app.schemas.common import Page
from app.services import approvals

router = APIRouter(tags=["audit"])


def _names(db: Session, ids: set[uuid.UUID | None]) -> dict[uuid.UUID, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).all())


@router.get("/audit-logs", response_model=Page[AuditLogOut])
def list_audit(
    actor_user_id: uuid.UUID | None = None, entity_type: str | None = None, entity_id: str | None = None,
    action: str | None = None, request_id: str | None = None, date_from: date | None = None, date_to: date | None = None,
    params: PageParams = Depends(), _: User = Depends(require("audit.read")), db: Session = Depends(get_db),
) -> dict:
    stmt = select(AuditLog).order_by(AuditLog.occurred_at.desc())
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if request_id:
        stmt = stmt.where(AuditLog.request_id == request_id)
    if date_from:
        stmt = stmt.where(AuditLog.occurred_at >= datetime.combine(date_from, time.min))
    if date_to:
        stmt = stmt.where(AuditLog.occurred_at < datetime.combine(date_to + timedelta(days=1), time.min))
    page = paginate(db, stmt, params)
    names = _names(db, {r.actor_user_id for r in page["items"]})
    page["items"] = [AuditLogOut.model_validate(r).model_copy(update={"actor_name": names.get(r.actor_user_id)})
                     for r in page["items"]]
    return page


@router.get("/audit-logs/entity/{entity_type}/{entity_id}", response_model=list[AuditLogOut])
def entity_history(entity_type: str, entity_id: str, user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> list[AuditLogOut]:
    """Change history of one record. Requires audit.read (managers/supervisors)."""
    if "audit.read" not in user.permission_codes:
        raise forbidden()
    rows = list(db.execute(select(AuditLog).where(AuditLog.entity_type == entity_type,
                                                  AuditLog.entity_id == entity_id)
                           .order_by(AuditLog.occurred_at.desc()).limit(200)).scalars())
    names = _names(db, {r.actor_user_id for r in rows})
    return [AuditLogOut.model_validate(r).model_copy(update={"actor_name": names.get(r.actor_user_id)}) for r in rows]


@router.get("/audit-logs/activity-summary")
def activity_summary(days: int = 7, _: User = Depends(require("audit.read")), db: Session = Depends(get_db)) -> list[dict]:
    """Per-employee activity counts (Manager: histori aktivitas karyawan)."""
    since = datetime.now() - timedelta(days=days)
    rows = db.execute(
        select(AuditLog.actor_user_id, User.full_name, func.count(), func.max(AuditLog.occurred_at))
        .join(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.occurred_at >= since)
        .group_by(AuditLog.actor_user_id, User.full_name)
        .order_by(func.count().desc())
    ).all()
    return [{"user_id": r[0], "full_name": r[1], "actions": r[2], "last_activity": r[3]} for r in rows]


# ---- approvals --------------------------------------------------------------

def _approval_out(db: Session, rows: list[ApprovalRequest]) -> list[ApprovalOut]:
    names = _names(db, {r.requested_by for r in rows} | {r.decided_by for r in rows})
    return [ApprovalOut.model_validate(r).model_copy(update={
        "requested_by_name": names.get(r.requested_by), "decided_by_name": names.get(r.decided_by)}) for r in rows]


@router.get("/approvals", response_model=Page[ApprovalOut])
def list_approvals(status: str | None = None, request_type: str | None = None, mine: bool = False,
                   params: PageParams = Depends(), user: User = Depends(get_current_user),
                   db: Session = Depends(get_db)) -> dict:
    stmt = select(ApprovalRequest).order_by(ApprovalRequest.created_at.desc())
    if mine or "approval.decide" not in user.permission_codes:
        stmt = stmt.where(ApprovalRequest.requested_by == user.id)
    elif user.role.data_scope == "department":
        stmt = stmt.where((ApprovalRequest.department_id == user.department_id)
                          | ApprovalRequest.department_id.is_(None) | (ApprovalRequest.requested_by == user.id))
    if status:
        stmt = stmt.where(ApprovalRequest.status == status)
    if request_type:
        stmt = stmt.where(ApprovalRequest.request_type == request_type)
    page = paginate(db, stmt, params)
    page["items"] = _approval_out(db, page["items"])
    return page


@router.post("/approvals/{request_id}/decide", response_model=ApprovalOut)
def decide(request_id: uuid.UUID, body: DecisionIn, user: User = Depends(require("approval.decide")),
           db: Session = Depends(get_db)) -> ApprovalOut:
    req = db.execute(select(ApprovalRequest).where(ApprovalRequest.id == request_id).with_for_update()).scalar_one_or_none()
    if not req:
        raise not_found("Permintaan approval")
    needed = approvals.DECIDE_PERMISSION.get(req.request_type)
    if needed and needed not in user.permission_codes:
        raise forbidden()
    if user.role.data_scope == "department" and req.department_id not in (None, user.department_id):
        raise forbidden("Permintaan berada di luar departemen Anda")
    approvals.decide(db, req, body.approve, body.note, allow_self=user.role.data_scope == "all")
    db.commit()
    return _approval_out(db, [req])[0]
