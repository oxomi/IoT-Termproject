"""pytest 공통 설정.

DB 테스트는 실제 PostgreSQL을 사용한다(SELECT FOR UPDATE, 부분 UNIQUE 검증).
  TEST_DATABASE_URL=postgresql+psycopg://postgres:비밀번호@localhost:5432/labgpu_test
지정하지 않으면 DB 테스트는 skip. 테스트 DB의 public 스키마는 매 실행마다 초기화되므로 전용 DB를 쓸 것.
"""
import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

def _from_dotenv(key: str) -> str | None:
    env_file = Path(__file__).resolve().parents[1] / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.partition("=")
            if sep and k.strip() == key:
                return v.strip()
    return None


TEST_DB = os.environ.get("TEST_DATABASE_URL") or _from_dotenv("TEST_DATABASE_URL")
os.environ["DATABASE_URL"] = TEST_DB or "postgresql+psycopg://invalid/invalid"
os.environ.setdefault("SESSION_SECRET", "test-session-secret")
os.environ["AGENT_TOKEN"] = "test-agent-token"
os.environ["AGENT_TOKENS"] = "mock-server-01=test-mock-token"
os.environ["REEVALUATE_ENABLED"] = "false"
os.environ["SMTP_HOST"] = ""  # .env에 SMTP가 있어도 테스트에서는 메일 워커를 띄우지 않음

from app.config import get_settings  # noqa: E402

T0 = datetime(2026, 12, 1, 3, 0, 0, tzinfo=timezone.utc)
APP_ROOT = Path(__file__).resolve().parents[1]


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


@pytest.fixture(scope="session")
def settings():
    return get_settings()


@pytest.fixture(scope="session")
def engine():
    if not TEST_DB:
        pytest.skip("TEST_DATABASE_URL 미설정: PostgreSQL 통합 테스트 skip")
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import text

    from app.db import get_engine

    eng = get_engine()
    with eng.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(APP_ROOT / "alembic.ini"))
    cfg.attributes["database_url"] = TEST_DB
    command.upgrade(cfg, "head")
    return eng


@pytest.fixture
def db(engine):
    from sqlalchemy import text

    from app.db import get_sessionmaker

    session = get_sessionmaker()()
    yield session
    session.close()
    with engine.begin() as conn:
        conn.execute(text(
            "TRUNCATE notifications, subscriptions, reservations, gpu_samples, agent_samples, gpus, "
            "gpu_servers, users CASCADE"
        ))


@pytest.fixture
def make_user(db):
    from app.models import User
    from app.security import hash_password

    def _make(username=None, password="password123", alias=None, display_name=None, email=None):
        username = username or f"user-{uuid.uuid4().hex[:6]}"
        u = User(username=username, display_name=display_name or username, gpu_account_alias=alias,
                 email=email, password_hash=hash_password(password))
        db.add(u)
        db.commit()
        return u

    return _make


@pytest.fixture
def server(db):
    from app.models import GpuServer

    s = GpuServer(id="lab-server-01", display_name="테스트 서버", source="real")
    db.add(s)
    db.commit()
    return s


def gpu_item(i=0, busy=False, users=None, valid=True, **kw):
    item = {
        "uuid": f"GPU-test-{i}", "index": i, "name": "RTX 3090",
        "memory_total_mib": 24576, "memory_used_mib": 15000 if busy else 10,
        "utilization_pct": 80 if busy else 0, "process_count": 1 if busy else 0,
        "users": users or [], "valid": valid,
    }
    item.update(kw)
    return item


def snapshot(collected_at, gpus, server_id="lab-server-01", source="real", sample_id=None, valid=True):
    from app.schemas import SnapshotIn

    return SnapshotIn(
        server_id=server_id, sample_id=sample_id or uuid.uuid4().hex, collected_at=collected_at,
        source=source, valid=valid, gpus=gpus,
    )


@pytest.fixture
def ingest(db, settings, server):
    """ingest(seconds, gpus, now_offset=0) — collected_at=T0+seconds, 서버 수신 시각은 그 직후."""
    from app.services.ingest import ingest_snapshot

    def _ingest(seconds, gpus, now_delay=1, **kw):
        return ingest_snapshot(db, snapshot(at(seconds), gpus, **kw), at(seconds + now_delay), settings)

    return _ingest


def get_gpu(db, i=0):
    from sqlalchemy import select

    from app.models import Gpu

    db.expire_all()
    return db.execute(select(Gpu).where(Gpu.gpu_uuid == f"GPU-test-{i}")).scalar_one()


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock(at(0))


@pytest.fixture
def client(engine, db, clock):
    from fastapi.testclient import TestClient

    from app.db import get_now
    from app.main import app

    app.dependency_overrides[get_now] = clock
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(client, username, password="password123"):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"X-CSRF-Token": r.json()["csrf_token"]}
