import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.pagination import PageParams, paginate
from app.core import audit
from app.core.context import set_reason
from app.core.db import get_db
from app.core.deps import get_current_user, require
from app.core.errors import bad_request, conflict, forbidden, not_found
from app.core.permissions import PERMISSIONS
from app.core.security import hash_password
from app.models.org import Permission, Role, User, UserSession, Zone
from app.schemas.common import Msg, Page
from app.schemas.org import (
    PermissionOut,
    ResetPasswordIn,
    RoleIn,
    RoleOut,
    RoleUpdate,
    SessionOut,
    UserCreate,
    UserLookup,
    UserOut,
    UserStatusIn,
    UserUpdate,
)

router = APIRouter(tags=["employees"])


@router.get("/users/lookup", response_model=list[UserLookup])
def lookup_users(q: str | None = None, department_id: uuid.UUID | None = None,
                 _: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[User]:
    """Minimal active-employee list for assignment pickers (any logged-in user)."""
    stmt = select(User).where(User.status == "active").order_by(User.full_name)
    if q:
        stmt = stmt.where(or_(User.full_name.ilike(f"%{q}%"), User.employee_code.ilike(f"%{q}%")))
    if department_id:
        stmt = stmt.where(User.department_id == department_id)
    return list(db.execute(stmt.limit(500)).unique().scalars())


@router.get("/users", response_model=Page[UserOut])
def list_users(
    q: str | None = None, department_id: uuid.UUID | None = None, role_id: uuid.UUID | None = None,
    zone_id: uuid.UUID | None = None, status: str | None = None, params: PageParams = Depends(),
    _: User = Depends(require("users.read")), db: Session = Depends(get_db),
) -> dict:
    stmt = select(User).order_by(User.full_name)
    if q:
        stmt = stmt.where(or_(User.full_name.ilike(f"%{q}%"), User.employee_code.ilike(f"%{q}%"),
                              User.email.ilike(f"%{q}%")))
    if department_id:
        stmt = stmt.where(User.department_id == department_id)
    if role_id:
        stmt = stmt.where(User.role_id == role_id)
    if zone_id:
        stmt = stmt.where(User.zones.any(Zone.id == zone_id))
    if status:
        stmt = stmt.where(User.status == status)
    return paginate(db, stmt, params)


@router.get("/users/{user_id}", response_model=UserOut)
def get_user(user_id: uuid.UUID, me: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    if user_id != me.id and "users.read" not in me.permission_codes:
        raise forbidden()
    user = db.get(User, user_id)
    if not user:
        raise not_found("Karyawan")
    return user


def _zones(db: Session, ids: list[uuid.UUID]) -> list[Zone]:
    zones = list(db.execute(select(Zone).where(Zone.id.in_(ids))).scalars()) if ids else []
    if len(zones) != len(set(ids)):
        raise bad_request("Zona tidak valid")
    return zones


def _guard_role_assignment(db: Session, me: User, role_id: uuid.UUID) -> None:
    role = db.get(Role, role_id)
    if role is None:
        raise bad_request("Role tidak valid")
    # Only holders of roles.manage may hand out the full-access Manager role.
    if role.data_scope == "all" and "roles.manage" not in me.permission_codes:
        raise forbidden("Tidak dapat memberikan role dengan akses penuh")


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserCreate, me: User = Depends(require("users.manage")), db: Session = Depends(get_db)) -> User:
    _guard_role_assignment(db, me, body.role_id)
    data = body.model_dump(exclude={"zone_ids", "password"})
    user = User(id=uuid.uuid4(), **data, password_hash=hash_password(body.password), must_change_password=True)
    user.email = user.email.lower()
    user.zones = _zones(db, body.zone_ids)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Kode karyawan atau email sudah digunakan") from exc
    db.refresh(user)
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: uuid.UUID, body: UserUpdate, me: User = Depends(require("users.manage")),
                db: Session = Depends(get_db)) -> User:
    user = db.get(User, user_id)
    if not user:
        raise not_found("Karyawan")
    data = body.model_dump(exclude_unset=True)
    if "role_id" in data and data["role_id"] is not None:
        _guard_role_assignment(db, me, data["role_id"])
        if user.id == me.id and data["role_id"] != user.role_id:
            raise bad_request("Tidak dapat mengubah role akun sendiri")
    if (zone_ids := data.pop("zone_ids", None)) is not None:
        user.zones = _zones(db, zone_ids)
    if "email" in data and data["email"]:
        data["email"] = data["email"].lower()
    for k, v in data.items():
        if k == "role_id" and v is None:
            continue
        setattr(user, k, v)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Kode karyawan atau email sudah digunakan") from exc
    db.refresh(user)
    return user


@router.post("/users/{user_id}/status", response_model=UserOut)
def set_status(user_id: uuid.UUID, body: UserStatusIn, me: User = Depends(require("users.manage")),
               db: Session = Depends(get_db)) -> User:
    user = db.get(User, user_id)
    if not user:
        raise not_found("Karyawan")
    if user.id == me.id:
        raise bad_request("Tidak dapat mengubah status akun sendiri")
    set_reason(body.reason)
    user.status = body.status
    if body.status != "active":
        db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
                   .values(revoked_at=datetime.now(UTC)))
    db.commit()
    db.refresh(user)
    return user


@router.post("/users/{user_id}/reset-password", response_model=Msg)
def reset_password(user_id: uuid.UUID, body: ResetPasswordIn, _: User = Depends(require("users.manage")),
                   db: Session = Depends(get_db)) -> Msg:
    user = db.get(User, user_id)
    if not user:
        raise not_found("Karyawan")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = True
    user.failed_login_count = 0
    user.locked_until = None
    db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
               .values(revoked_at=datetime.now(UTC)))
    audit.record(db, "reset_password", "users", user.id)
    db.commit()
    return Msg(message="Password direset. Karyawan wajib menggantinya saat login.")


@router.get("/users/{user_id}/sessions", response_model=list[SessionOut])
def user_sessions(user_id: uuid.UUID, _: User = Depends(require("users.manage")),
                  db: Session = Depends(get_db)) -> list[UserSession]:
    return list(db.execute(select(UserSession).where(UserSession.user_id == user_id)
                           .order_by(UserSession.created_at.desc()).limit(50)).scalars())


# ---- roles & permissions ---------------------------------------------------

@router.get("/permissions", response_model=list[PermissionOut])
def list_permissions(_: User = Depends(require("users.read")), db: Session = Depends(get_db)) -> list[Permission]:
    return list(db.execute(select(Permission).order_by(Permission.module, Permission.code)).scalars())


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[Role]:
    return list(db.execute(select(Role).order_by(Role.name)).scalars())


def _perms(db: Session, codes: list[str]) -> list[Permission]:
    unknown = set(codes) - set(PERMISSIONS)
    if unknown:
        raise bad_request(f"Permission tidak dikenal: {', '.join(sorted(unknown))}")
    return list(db.execute(select(Permission).where(Permission.code.in_(codes))).scalars()) if codes else []


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleIn, _: User = Depends(require("roles.manage")), db: Session = Depends(get_db)) -> Role:
    role = Role(id=uuid.uuid4(), code=body.code, name=body.name, description=body.description,
                data_scope=body.data_scope, is_system=False)
    role.permissions = _perms(db, body.permission_codes)
    db.add(role)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Kode atau nama role sudah digunakan") from exc
    return role


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: uuid.UUID, body: RoleUpdate, me: User = Depends(require("roles.manage")),
                db: Session = Depends(get_db)) -> Role:
    role = db.get(Role, role_id)
    if not role:
        raise not_found("Role")
    data = body.model_dump(exclude_unset=True)
    if role.code == "manager" and ("permission_codes" in data or "data_scope" in data):
        raise bad_request("Role Manager selalu memiliki akses penuh dan tidak dapat dikurangi")
    if (codes := data.pop("permission_codes", None)) is not None:
        if role.id == me.role_id and "roles.manage" not in codes:
            raise bad_request("Tidak dapat menghapus izin roles.manage dari role sendiri")
        role.permissions = _perms(db, codes)
    for k, v in data.items():
        setattr(role, k, v)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise conflict("Nama role sudah digunakan") from exc
    return role


@router.delete("/roles/{role_id}", response_model=Msg)
def delete_role(role_id: uuid.UUID, _: User = Depends(require("roles.manage")), db: Session = Depends(get_db)) -> Msg:
    role = db.get(Role, role_id)
    if not role:
        raise not_found("Role")
    if role.is_system:
        raise bad_request("Role bawaan sistem tidak dapat dihapus")
    if db.execute(select(User.id).where(User.role_id == role.id).limit(1)).first():
        raise conflict("Role masih digunakan oleh karyawan")
    db.delete(role)
    db.commit()
    return Msg(message="Role dihapus")


@router.get("/users-meta/permission-catalogue")
def permission_catalogue(_: User = Depends(get_current_user)) -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = {}
    for code, (module, desc) in PERMISSIONS.items():
        out.setdefault(module, []).append({"code": code, "description": desc})
    return out
