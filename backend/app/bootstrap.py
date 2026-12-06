"""Idempotent reference-data bootstrap (NOT demo data).

Creates the permission catalogue, the seven default roles from the blueprint,
system workflow statuses and default priorities. Existing rows edited through
the UI are never overwritten, except that the Manager role always receives
every permission (Manager = full access)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import DEFAULT_ROLES, PERMISSIONS
from app.core.security import hash_password
from app.models.master import Priority, StatusDefinition
from app.models.org import Permission, Role, User

SYSTEM_STATUSES: dict[str, list[tuple[str, str, str, str]]] = {
    # module: [(code, name, category, color)]
    "task": [
        # Blueprint §4.4: Draft, Open, In Progress, Blocked, In Review, Completed, Cancelled
        ("draft", "Draft", "open", "#94a3b8"),
        ("open", "Terbuka", "open", "#64748b"),
        ("in_progress", "Sedang Dikerjakan", "in_progress", "#2563eb"),
        ("blocked", "Terhambat", "on_hold", "#d97706"),
        ("in_review", "Menunggu Review", "in_progress", "#7c3aed"),
        ("completed", "Selesai", "done", "#16a34a"),
        ("cancelled", "Dibatalkan", "cancelled", "#94a3b8"),
    ],
    "event": [
        ("draft", "Draft", "open", "#64748b"),
        ("planned", "Direncanakan", "open", "#0ea5e9"),
        ("preparation", "Persiapan", "in_progress", "#6366f1"),
        ("ready", "Siap", "in_progress", "#2563eb"),
        ("ongoing", "Berlangsung", "in_progress", "#d97706"),
        ("completed", "Selesai", "done", "#16a34a"),
        ("cancelled", "Dibatalkan", "cancelled", "#94a3b8"),
    ],
    "maintenance": [
        ("open", "Dilaporkan", "open", "#dc2626"),
        ("assigned", "Ditugaskan", "open", "#0ea5e9"),
        ("in_progress", "Dikerjakan", "in_progress", "#2563eb"),
        ("waiting_parts", "Menunggu Suku Cadang", "on_hold", "#d97706"),
        ("resolved", "Selesai Diperbaiki", "in_progress", "#16a34a"),
        ("verified", "Terverifikasi", "done", "#0d9488"),
        ("closed", "Ditutup", "done", "#15803d"),
        ("cancelled", "Dibatalkan", "cancelled", "#94a3b8"),
    ],
    "work_order": [
        ("planned", "Direncanakan", "open", "#64748b"),
        ("in_progress", "Dikerjakan", "in_progress", "#2563eb"),
        ("completed", "Selesai", "done", "#16a34a"),
        ("cancelled", "Dibatalkan", "cancelled", "#94a3b8"),
    ],
    "operational_report": [
        ("draft", "Draft", "open", "#64748b"),
        ("submitted", "Dikirim", "in_progress", "#2563eb"),
        ("reviewed", "Ditinjau", "done", "#16a34a"),
    ],
}

DEFAULT_PRIORITIES = [
    ("low", "Rendah", 1, "#64748b"),
    ("medium", "Sedang", 2, "#2563eb"),
    ("high", "Tinggi", 3, "#d97706"),
    ("urgent", "Mendesak", 4, "#dc2626"),
]


def sync_permissions(db: Session) -> dict[str, Permission]:
    existing = {p.code: p for p in db.execute(select(Permission)).scalars()}
    for code, (module, desc) in PERMISSIONS.items():
        if code in existing:
            existing[code].module, existing[code].description = module, desc
        else:
            existing[code] = Permission(id=uuid.uuid4(), code=code, module=module, description=desc)
            db.add(existing[code])
    db.flush()
    return existing


def ensure_roles(db: Session, perms: dict[str, Permission]) -> None:
    roles = {r.code: r for r in db.execute(select(Role)).scalars()}
    for code, spec in DEFAULT_ROLES.items():
        role = roles.get(code)
        if role is None:
            role = Role(id=uuid.uuid4(), code=code, name=spec["name"], description=spec["description"],
                        data_scope=spec["data_scope"], is_system=True)
            role.permissions = [perms[p] for p in spec["permissions"] if p in perms]
            db.add(role)
        elif code == "manager":
            have = {p.code for p in role.permissions}
            role.permissions.extend(p for c, p in perms.items() if c not in have)
    db.flush()


DEFAULT_STATUS = {"task": "open"}


def ensure_statuses(db: Session) -> None:
    existing = {(s.module, s.code) for s in db.execute(select(StatusDefinition)).scalars()}
    for module, rows in SYSTEM_STATUSES.items():
        for i, (code, name, cat, color) in enumerate(rows):
            if (module, code) not in existing:
                db.add(StatusDefinition(id=uuid.uuid4(), module=module, code=code, name=name, category=cat,
                                        color=color, sort_order=(i + 1) * 10, is_system=True,
                                        is_default=(code == DEFAULT_STATUS.get(module, rows[0][0]))))
    db.flush()


def ensure_priorities(db: Session) -> None:
    if db.execute(select(Priority.id).limit(1)).first():
        return
    for code, name, level, color in DEFAULT_PRIORITIES:
        db.add(Priority(id=uuid.uuid4(), code=code, name=name, level=level, color=color))
    db.flush()


def bootstrap(db: Session) -> None:
    perms = sync_permissions(db)
    ensure_roles(db, perms)
    ensure_statuses(db)
    ensure_priorities(db)
    db.commit()


def create_admin(db: Session, email: str, password: str, full_name: str, employee_code: str = "ADM-001") -> User:
    role = db.execute(select(Role).where(Role.code == "manager")).scalar_one()
    user = User(id=uuid.uuid4(), employee_code=employee_code, full_name=full_name, email=email.lower(),
                password_hash=hash_password(password), role_id=role.id, status="active",
                must_change_password=True)
    db.add(user)
    db.commit()
    return user
