import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

os.environ.setdefault("PLAYOPS_ENV", "test")
os.environ.setdefault("PLAYOPS_DATABASE_URL",
                      os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://playops:playops@localhost:5432/playops_test"))
os.environ.setdefault("PLAYOPS_STORAGE_LOCAL_PATH", "/tmp/playops-test-storage")

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from alembic import command  # noqa: E402
from app.bootstrap import bootstrap  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.db import get_db  # noqa: E402
from app.core.security import create_access_token, hash_password, hash_token  # noqa: E402
from app.main import app  # noqa: E402
from app.models.org import Department, Role, User, UserSession, Zone  # noqa: E402

DB_URL = get_settings().database_url
BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session")
def engine():
    eng = create_engine(DB_URL)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(BACKEND_DIR, "alembic"))
    cfg.attributes["database_url"] = DB_URL
    command.upgrade(cfg, "head")
    with Session(eng) as s:
        bootstrap(s)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine) -> Iterator[Session]:
    conn = engine.connect()
    trans = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


@pytest.fixture
def client(db) -> Iterator[TestClient]:
    app.dependency_overrides[get_db] = lambda: db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


class Factory:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.n = 0

    def role(self, code: str) -> Role:
        return self.db.execute(select(Role).where(Role.code == code)).scalar_one()

    def department(self, name: str | None = None) -> Department:
        self.n += 1
        d = Department(id=uuid.uuid4(), code=f"D{self.n}{uuid.uuid4().hex[:4]}", name=name or f"Dept {uuid.uuid4().hex[:6]}")
        self.db.add(d)
        self.db.flush()
        return d

    def zone(self, name: str | None = None) -> Zone:
        z = Zone(id=uuid.uuid4(), code=f"Z{uuid.uuid4().hex[:6]}", name=name or f"Zone {uuid.uuid4().hex[:6]}")
        self.db.add(z)
        self.db.flush()
        return z

    def user(self, role: str = "staff", department: Department | None = None, zones: list[Zone] | None = None,
             password: str = "password-123") -> User:
        self.n += 1
        tag = uuid.uuid4().hex[:6]
        u = User(id=uuid.uuid4(), employee_code=f"E{tag}", full_name=f"{role} {tag}", email=f"{tag}@playops-test.id",
                 password_hash=hash_password(password), role_id=self.role(role).id, status="active",
                 department_id=department.id if department else None)
        u.zones = zones or []
        self.db.add(u)
        self.db.flush()
        self.db.refresh(u)
        return u

    def headers(self, user: User) -> dict[str, str]:
        now = datetime.now(UTC)
        sess = UserSession(id=uuid.uuid4(), user_id=user.id, refresh_token_hash=hash_token(uuid.uuid4().hex),
                           created_at=now, expires_at=now + timedelta(days=1), last_used_at=now)
        self.db.add(sess)
        self.db.flush()
        return {"Authorization": f"Bearer {create_access_token(user.id, sess.id)}"}


@pytest.fixture
def f(db) -> Factory:
    return Factory(db)
