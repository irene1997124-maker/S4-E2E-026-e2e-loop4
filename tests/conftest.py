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

# ──────────────────────────────────────────────────────────────────────
# 關鍵：測試期間，app.db 的 DATABASE_URL 必須指向測試庫。
# app.db 在 import 時就會 build_engine()，所以呢裡一定要在 import app.db
# 之前改好環境變數，否則 API（用 app.db.SessionLocal）會讀主庫，
# 而測試資料寫在測試庫 → 404 / 計數為 0。
# ──────────────────────────────────────────────────────────────────────
os.environ.setdefault(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://member_space@127.0.0.1:5432/member_space_test",
)
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from app.db import build_engine  # noqa: E402
from app.models import Base  # noqa: E402
from scripts.seed import seed_loop4  # noqa: E402

from sqlalchemy.orm import sessionmaker  # noqa: E402


def _test_database_url() -> str:
    return os.environ["TEST_DATABASE_URL"].strip()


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
    """
    FastAPI TestClient（starlette 提供）。

    註：httpx 0.28+ 嘅 ASGITransport 已移除 sync `__enter__`，
    所以同步測試要用 TestClient（內部以 portal 驅動 ASGI app），
    而不是 `with httpx.Client(transport=ASGITransport(app))`。
    """
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def period(scenario) -> str:
    return scenario["period"]
