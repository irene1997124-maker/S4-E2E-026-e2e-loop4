"""
S4-E2E-026 · pytest 共用 fixture。

策略：
  - 測試用獨立資料庫（TEST_DATABASE_URL，或 DATABASE_URL + "_test"）
  - 每個測試 session 建一次表、構造一次 loop4 場景
  - FastAPI 用 httpx ASGITransport 驅動（同行程，唔使起真實 socket）
"""

from __future__ import annotations

import os
import sys

import pytest
from sqlalchemy.orm import Session

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db import build_engine  # noqa: E402
from app.models import Base  # noqa: E402
from scripts.seed import seed_loop4  # noqa: E402

from sqlalchemy.orm import sessionmaker  # noqa: E402


def _test_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if url:
        return url
    base = os.environ.get("DATABASE_URL", "").strip()
    if not base:
        raise RuntimeError(
            "請設定 TEST_DATABASE_URL 或 DATABASE_URL"
            "（參考 .env.example / docker/docker-compose.yml）。"
        )
    return base


@pytest.fixture(scope="session")
def engine():
    eng = build_engine(_test_database_url())
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)


@pytest.fixture(scope="session")
def session_factory(engine):
    """
    測試專用 Session 工廠。

    要點：唔可以用 app.db 的 module-level SessionLocal，
    因為佢 bind 住 app.db 預設 engine（DATABASE_URL），
    而測試要行 TEST_DATABASE_URL —— 否則測試會寫入正式庫。
    """
    return sessionmaker(
        bind=engine, autoflush=False, expire_on_commit=False, future=True
    )


@pytest.fixture(scope="session")
def scenario(session_factory) -> dict:
    """構造一次 loop4 場景，整個測試 session 共用。"""
    with session_factory() as session:
        result = seed_loop4(session)
        session.commit()
    return result


@pytest.fixture()
def db_session(session_factory) -> Session:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(engine, scenario):
    """httpx 客戶端，直接打 ASGI app。"""
    import httpx

    from app.main import app

    transport = httpx.ASGITransport(app=app)
    with httpx.Client(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest.fixture(scope="session")
def period(scenario) -> str:
    return scenario["period"]
