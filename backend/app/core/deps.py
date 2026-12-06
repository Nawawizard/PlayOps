import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import unquote

import jwt
from fastapi import Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.context import RequestContext, get_context, set_context
from app.core.db import get_db
from app.core.errors import AppError, forbidden
from app.core.security import decode_access_token
from app.models.org import User, UserSession

bearer = HTTPBearer(auto_error=False)
_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class RequestContextMiddleware:
    """Creates the mutable per-request context object *before* the endpoint runs,
    so dependencies executed in worker threads can fill in the actor."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        client = scope.get("client")
        ip = headers.get("x-forwarded-for", "").split(",")[0].strip() or (client[0] if client else None)
        reason = headers.get("x-change-reason")
        # Correlation id (blueprint §9): accept a well-formed X-Request-ID from the proxy, otherwise generate one.
        rid = headers.get("x-request-id", "")
        request_id = rid if _REQUEST_ID.match(rid) else uuid.uuid4().hex
        set_context(RequestContext(
            ip_address=ip,
            user_agent=headers.get("user-agent"),
            reason=unquote(reason)[:1000] if reason else None,
            request_id=request_id,
        ))

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                message.setdefault("headers", [])
                message["headers"] = [*message["headers"], (b"x-request-id", request_id.encode())]
            await send(message)

        await self.app(scope, receive, send_with_id if scope["type"] == "http" else send)


def _unauthorized(msg: str = "Sesi tidak valid, silakan login kembali") -> AppError:
    return AppError(401, msg, "unauthorized")


def authenticate_token(db: Session, token: str) -> User:
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise _unauthorized() from exc
    sess = db.get(UserSession, session_id)
    if sess is None or sess.revoked_at is not None or sess.user_id != user_id:
        raise _unauthorized()
    user = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if user is None or user.status != "active":
        raise _unauthorized("Akun tidak aktif")
    return user


PASSWORD_CHANGE_ALLOWED = ("/auth/me", "/auth/change-password", "/auth/logout")


def get_current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise _unauthorized("Login diperlukan")
    user = authenticate_token(db, creds.credentials)
    get_context().user_id = user.id
    request.state.user = user
    if user.must_change_password and not request.url.path.endswith(PASSWORD_CHANGE_ALLOWED):
        # Temporary passwords (new account / admin reset) only unlock the change-password flow.
        raise AppError(status.HTTP_403_FORBIDDEN, "Ganti password sementara Anda terlebih dahulu", "password_change_required")
    return user


def require(*perms: str) -> Callable[..., User]:
    """Dependency: the user must hold ALL listed permissions."""

    def checker(user: User = Depends(get_current_user)) -> User:
        missing = [p for p in perms if p not in user.permission_codes]
        if missing:
            raise forbidden()
        return user

    return checker


def require_any(*perms: str) -> Callable[..., User]:
    def checker(user: User = Depends(get_current_user)) -> User:
        if not user.permission_codes.intersection(perms):
            raise forbidden()
        return user

    return checker


@dataclass
class DataScope:
    """Row-level visibility derived from the user's role (all/department/zone/own)."""

    user: User

    @property
    def level(self) -> str:
        return self.user.role.data_scope

    @property
    def is_all(self) -> bool:
        return self.level == "all"

    def allows(self, *, department_id: uuid.UUID | None = None, zone_id: uuid.UUID | None = None,
               owner_ids: tuple[uuid.UUID | None, ...] = ()) -> bool:
        if self.is_all:
            return True
        if self.user.id in owner_ids:
            return True
        if self.level == "department" and department_id is not None and department_id == self.user.department_id:
            return True
        return self.level == "zone" and zone_id is not None and zone_id in self.user.zone_ids


def get_scope(user: User = Depends(get_current_user)) -> DataScope:
    return DataScope(user)


def now_utc() -> datetime:
    return datetime.now(UTC)
