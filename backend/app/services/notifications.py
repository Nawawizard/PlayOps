import uuid
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.ws import hub
from app.models.common import Notification
from app.models.org import User


def notify(
    db: Session,
    user_ids: Iterable[uuid.UUID | None],
    type_: str,
    title: str,
    body: str | None = None,
    link: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    exclude: uuid.UUID | None = None,
) -> None:
    """Persist notifications; they are pushed over WebSocket after commit."""
    now = datetime.now(UTC)
    targets = {u for u in user_ids if u is not None and u != exclude}
    pending: list[tuple[uuid.UUID, dict[str, Any]]] = db.info.setdefault("pending_ws", [])
    for uid in targets:
        n = Notification(id=uuid.uuid4(), user_id=uid, type=type_, title=title, body=body, link=link,
                         entity_type=entity_type, entity_id=entity_id, created_at=now)
        db.add(n)
        pending.append((uid, {"kind": "notification", "id": str(n.id), "type": type_, "title": title,
                              "body": body, "link": link, "created_at": now.isoformat()}))


def users_with_permission(db: Session, perm: str) -> list[uuid.UUID]:
    users = db.execute(select(User).where(User.status == "active")).unique().scalars().all()
    return [u.id for u in users if perm in u.permission_codes]


@event.listens_for(Session, "after_commit")
def _push(session: Session) -> None:
    pending = session.info.pop("pending_ws", None)
    if not pending:
        return
    for uid, msg in pending:
        hub.publish([uid], msg)


@event.listens_for(Session, "after_rollback")
def _drop(session: Session) -> None:
    session.info.pop("pending_ws", None)
