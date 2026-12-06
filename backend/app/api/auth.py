import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core import audit
from app.core.config import get_settings
from app.core.context import get_context
from app.core.db import get_db
from app.core.deps import get_current_user
from app.core.errors import AppError, bad_request
from app.core.security import (
    create_access_token,
    hash_password,
    hash_token,
    needs_rehash,
    new_refresh_token,
    verify_password,
)
from app.models.org import User, UserSession
from app.schemas.auth import ChangePasswordIn, LoginIn, MeOut, RefreshIn, TokenOut
from app.schemas.common import Msg

router = APIRouter(prefix="/auth", tags=["auth"])
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password")


def me_out(user: User) -> MeOut:
    return MeOut.model_validate({
        **{k: getattr(user, k) for k in ("id", "employee_code", "full_name", "email", "phone",
                                          "role", "department", "position", "zones", "must_change_password")},
        "permissions": sorted(user.permission_codes),
    })


def _issue(db: Session, user: User, request: Request) -> TokenOut:
    s = get_settings()
    now = datetime.now(UTC)
    refresh = new_refresh_token()
    sess = UserSession(id=uuid.uuid4(), user_id=user.id, refresh_token_hash=hash_token(refresh), created_at=now,
                       expires_at=now + timedelta(days=s.refresh_token_days), last_used_at=now,
                       ip_address=get_context().ip_address,
                       user_agent=(request.headers.get("user-agent") or "")[:255])
    db.add(sess)
    db.flush()
    return TokenOut(access_token=create_access_token(user.id, sess.id), refresh_token=refresh,
                    expires_in=s.access_token_minutes * 60)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    s = get_settings()
    now = datetime.now(UTC)
    user = db.execute(select(User).where(User.email == body.email.lower())).unique().scalar_one_or_none()
    invalid = AppError(401, "Email atau password salah", "invalid_credentials")
    if user is None:
        verify_password(body.password, _DUMMY_HASH)  # equalise timing
        raise invalid
    if user.locked_until and user.locked_until > now:
        raise AppError(423, "Akun dikunci sementara karena terlalu banyak percobaan login gagal", "locked")
    if not verify_password(body.password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= s.login_max_attempts:
            user.locked_until = now + timedelta(minutes=s.login_lock_minutes)
            user.failed_login_count = 0
        audit.record(db, "login_failed", "users", user.id, actor_user_id=user.id)
        db.commit()
        raise invalid
    if user.status != "active":
        raise AppError(403, "Akun tidak aktif. Hubungi manajer.", "inactive")
    get_context().user_id = user.id
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    tokens = _issue(db, user, request)
    audit.record(db, "login", "users", user.id)
    db.commit()
    return tokens


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)) -> TokenOut:
    now = datetime.now(UTC)
    sess = db.execute(
        select(UserSession).where(UserSession.refresh_token_hash == hash_token(body.refresh_token)).with_for_update()
    ).scalar_one_or_none()
    if sess is None or sess.revoked_at is not None or sess.expires_at < now:
        raise AppError(401, "Sesi berakhir, silakan login kembali", "unauthorized")
    user = db.get(User, sess.user_id)
    if user is None or user.status != "active":
        raise AppError(401, "Akun tidak aktif", "unauthorized")
    # rotate: revoke the old session, issue a new one
    sess.revoked_at = now
    tokens = _issue(db, user, request)
    db.commit()
    return tokens


@router.post("/logout", response_model=Msg)
def logout(body: RefreshIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Msg:
    db.execute(update(UserSession).where(UserSession.user_id == user.id,
                                         UserSession.refresh_token_hash == hash_token(body.refresh_token))
               .values(revoked_at=datetime.now(UTC)))
    audit.record(db, "logout", "users", user.id)
    db.commit()
    return Msg(message="Logout berhasil")


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)) -> MeOut:
    return me_out(user)


@router.post("/change-password", response_model=Msg)
def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db)) -> Msg:
    if not verify_password(body.current_password, user.password_hash):
        raise bad_request("Password saat ini salah", "invalid_password")
    if body.current_password == body.new_password:
        raise bad_request("Password baru harus berbeda")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    audit.record(db, "change_password", "users", user.id)
    db.commit()
    return Msg(message="Password berhasil diubah")
