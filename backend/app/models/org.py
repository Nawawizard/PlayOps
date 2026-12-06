import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, Column, ForeignKey, Index, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, Entity, UUIDPk

DATA_SCOPES = ("all", "department", "zone", "own")
USER_STATUSES = ("active", "inactive", "suspended")

role_permissions = Table(
    "role_permissions",
    Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)

user_zones = Table(
    "user_zones",
    Base.metadata,
    Column("user_id", ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("zone_id", ForeignKey("zones.id", ondelete="CASCADE"), primary_key=True),
)


class Department(Base, Entity):
    __tablename__ = "departments"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    head_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL", use_alter=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Position(Base, Entity):
    __tablename__ = "positions"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    level: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Zone(Base, Entity):
    __tablename__ = "zones"
    __audited__ = True
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    supervisor_user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL", use_alter=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Permission(Base, UUIDPk):
    """Permission codes are defined in code (app.core.permissions) and synced to the
    database at startup; which role gets which permission is managed through the UI."""

    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(80), unique=True)
    module: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(String(255))


class Role(Base, Entity):
    __tablename__ = "roles"
    __audited__ = True
    __table_args__ = (CheckConstraint(f"data_scope IN {DATA_SCOPES}", name="data_scope"),)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    data_scope: Mapped[str] = mapped_column(String(20), default="own")
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, lazy="selectin")


class User(Base, Entity):
    __tablename__ = "users"
    __audited__ = True
    __table_args__ = (
        CheckConstraint(f"status IN {USER_STATUSES}", name="status"),
        Index("ix_users_department_id", "department_id"),
    )
    employee_code: Mapped[str] = mapped_column(String(30), unique=True)
    full_name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    phone: Mapped[str | None] = mapped_column(String(40))
    password_hash: Mapped[str] = mapped_column(String(255))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    position_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("positions.id", ondelete="SET NULL"))
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="RESTRICT"))
    status: Mapped[str] = mapped_column(String(20), default="active")
    join_date: Mapped[datetime | None] = mapped_column()
    last_login_at: Mapped[datetime | None] = mapped_column()
    failed_login_count: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column()
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)

    role: Mapped[Role] = relationship(lazy="joined", foreign_keys=[role_id])
    department: Mapped[Department | None] = relationship(lazy="joined", foreign_keys=[department_id])
    position: Mapped[Position | None] = relationship(lazy="joined", foreign_keys=[position_id])
    zones: Mapped[list[Zone]] = relationship(secondary=user_zones, lazy="selectin")

    @property
    def permission_codes(self) -> set[str]:
        return {p.code for p in self.role.permissions}

    @property
    def zone_ids(self) -> list[uuid.UUID]:
        return [z.id for z in self.zones]


class UserSession(Base, UUIDPk):
    """Server-side session: holds a hashed, rotating refresh token so sessions can
    be listed and revoked (logout, account deactivation, password change)."""

    __tablename__ = "user_sessions"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column()
    last_used_at: Mapped[datetime] = mapped_column()
    revoked_at: Mapped[datetime | None] = mapped_column()
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
