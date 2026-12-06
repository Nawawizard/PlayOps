import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core import audit
from app.core.context import get_context
from app.core.errors import bad_request
from app.models.audit import ApprovalRequest
from app.services.notifications import notify, users_with_permission

# request_type -> (on_approve, on_reject); registered by the owning modules.
Handler = Callable[[Session, ApprovalRequest], None]
HANDLERS: dict[str, tuple[Handler, Handler]] = {}
# request_type -> permission needed to decide (in addition to approval.decide)
DECIDE_PERMISSION: dict[str, str] = {}


def register(request_type: str, permission: str, on_approve: Handler, on_reject: Handler) -> None:
    HANDLERS[request_type] = (on_approve, on_reject)
    DECIDE_PERMISSION[request_type] = permission


def create_request(
    db: Session, request_type: str, entity_type: str, entity_id: uuid.UUID, title: str,
    payload: dict[str, Any] | None = None, department_id: uuid.UUID | None = None,
) -> ApprovalRequest:
    req = ApprovalRequest(
        id=uuid.uuid4(), request_type=request_type, entity_type=entity_type, entity_id=entity_id,
        title=title, payload=payload, status="pending", requested_by=get_context().user_id,
        department_id=department_id,
    )
    db.add(req)
    db.flush()
    perm = DECIDE_PERMISSION.get(request_type, "approval.decide")
    approvers = [u for u in users_with_permission(db, "approval.decide") if u in set(users_with_permission(db, perm))]
    notify(db, approvers, "approval_request", f"Permintaan approval: {title}", link="/approvals",
           entity_type="approval_request", entity_id=req.id, exclude=get_context().user_id)
    return req


def decide(db: Session, req: ApprovalRequest, approve: bool, note: str | None, allow_self: bool = False) -> ApprovalRequest:
    if req.status != "pending":
        raise bad_request("Permintaan approval sudah diputuskan")
    actor = get_context().user_id
    if not allow_self and actor is not None and actor == req.requested_by:
        raise bad_request("Tidak dapat menyetujui permintaan sendiri", "self_approval")
    if not approve and not (note and note.strip()):
        raise bad_request("Catatan wajib diisi saat menolak", "note_required")
    on_approve, on_reject = HANDLERS[req.request_type]
    (on_approve if approve else on_reject)(db, req)
    req.status = "approved" if approve else "rejected"
    req.decided_by = actor
    req.decided_at = datetime.now(UTC)
    req.decision_note = note
    db.flush()
    audit.record(db, "approve" if approve else "reject", req.entity_type, req.entity_id,
                 after={"request_id": req.id, "request_type": req.request_type, "note": note},
                 reason=note, approval_status=req.status)
    notify(db, [req.requested_by], "approval_decision",
           f"{'Disetujui' if approve else 'Ditolak'}: {req.title}", body=note, link="/approvals",
           entity_type="approval_request", entity_id=req.id)
    return req
