"""Automatic audit trail.

* Every model mixing in `Stamped` gets created_by/updated_by from the
  authenticated user held in the request context. Client payloads never carry
  these fields, so staff cannot change who entered the data.
* Every model with `__audited__ = True` gets an append-only audit_logs row for
  create / update / delete with before/after JSON and the change reason.
* Services call `record()` for domain actions (login, approve, post stock...).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import event, insert, inspect
from sqlalchemy.orm import Session

from app.core.context import get_context
from app.models.audit import AuditLog
from app.models.base import Base, Stamped

STAMP_FIELDS = {"created_at", "updated_at", "created_by", "updated_by"}


def to_jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (uuid.UUID, Decimal)):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {k: to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, Base):
        return str(getattr(value, "id", value))
    return str(value)


def snapshot(obj: Base) -> dict[str, Any]:
    mapper = inspect(obj).mapper
    exclude = set(getattr(obj, "__audit_exclude__", ()))
    data = {
        col.key: to_jsonable(getattr(obj, col.key))
        for col in mapper.column_attrs
        if col.key not in exclude
    }
    return data


def _entity_id(obj: Base) -> str | None:
    ident = inspect(obj).identity
    if ident:
        return ":".join(str(i) for i in ident)
    pk = getattr(obj, "id", None)
    return str(pk) if pk is not None else None


def _diff(obj: Base) -> tuple[dict[str, Any], dict[str, Any]]:
    state = inspect(obj)
    exclude = set(getattr(obj, "__audit_exclude__", ())) | STAMP_FIELDS
    before: dict[str, Any] = {}
    after: dict[str, Any] = {}
    for col in state.mapper.column_attrs:
        key = col.key
        hist = state.attrs[key].history
        if not hist.has_changes():
            continue
        if key in exclude:
            if key == "password_hash":
                before[key] = "***"
                after[key] = "*** (changed)"
            continue
        old = hist.deleted[0] if hist.deleted else None
        new = hist.added[0] if hist.added else None
        if old == new:
            continue
        before[key] = to_jsonable(old)
        after[key] = to_jsonable(new)
    # many-to-many collections (assignees, zones, role permissions)
    for rel in state.mapper.relationships:
        if rel.secondary is None:
            continue
        hist = state.attrs[rel.key].history
        if not (hist.added or hist.deleted):
            continue
        current = [str(getattr(o, "id", o)) for o in getattr(obj, rel.key)]
        removed = {str(getattr(o, "id", o)) for o in hist.deleted}
        added = {str(getattr(o, "id", o)) for o in hist.added}
        previous = sorted((set(current) - added) | removed)
        before[rel.key] = previous
        after[rel.key] = sorted(current)
    return before, after


def _row(action: str, obj_type: str, entity_id: str | None, before: Any, after: Any) -> dict[str, Any]:
    ctx = get_context()
    return {
        "id": uuid.uuid4(),
        "actor_user_id": ctx.user_id,
        "action": action,
        "entity_type": obj_type,
        "entity_id": entity_id,
        "before_json": before,
        "after_json": after,
        "reason": ctx.reason,
        "ip_address": ctx.ip_address,
        "request_id": ctx.request_id,
        "user_agent": (ctx.user_agent or "")[:255] or None,
    }


@event.listens_for(Session, "before_flush")
def _stamp(session: Session, flush_context: Any, instances: Any) -> None:
    user_id = get_context().user_id
    for obj in session.new:
        if isinstance(obj, Stamped) and user_id is not None:
            obj.created_by = user_id
            obj.updated_by = user_id
    for obj in session.dirty:
        if isinstance(obj, Stamped) and user_id is not None and session.is_modified(obj, include_collections=True):
            obj.updated_by = user_id


@event.listens_for(Session, "after_flush")
def _audit(session: Session, flush_context: Any) -> None:
    rows: list[dict[str, Any]] = []
    for obj in session.new:
        if getattr(obj, "__audited__", False):
            rows.append(_row("create", obj.__tablename__, _entity_id(obj), None, snapshot(obj)))
    for obj in session.dirty:
        if getattr(obj, "__audited__", False) and session.is_modified(obj, include_collections=True):
            before, after = _diff(obj)
            if before or after:
                rows.append(_row("update", obj.__tablename__, _entity_id(obj), before, after))
    for obj in session.deleted:
        if getattr(obj, "__audited__", False):
            rows.append(_row("delete", obj.__tablename__, _entity_id(obj), snapshot(obj), None))
    if rows:
        session.connection().execute(insert(AuditLog), rows)


def record(
    session: Session,
    action: str,
    entity_type: str,
    entity_id: Any = None,
    before: Any = None,
    after: Any = None,
    reason: str | None = None,
    approval_status: str | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> None:
    """Explicit domain-level audit entry (login, approve, post, status change...)."""
    row = _row(action, entity_type, str(entity_id) if entity_id is not None else None,
               to_jsonable(before), to_jsonable(after))
    if reason is not None:
        row["reason"] = reason
    if actor_user_id is not None:
        row["actor_user_id"] = actor_user_id
    row["approval_status"] = approval_status
    session.execute(insert(AuditLog), [row])
