"""
S4-E2E-026 · 資料庫連線與 Session 管理。

配置與密鑰只從環境變數讀取（工單統一技術約定）。
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

#: 默認連線字串（本地開發用 trust 認證，無密碼）。
#: 部署時必須以環境變數 DATABASE_URL 覆蓋 —— 憑證不落於程式碼。
DEFAULT_DATABASE_URL = "postgresql+psycopg://member_space@127.0.0.1:5432/member_space"


def database_url() -> str:
    """從環境變數讀取資料庫連線字串。"""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "缺少環境變數 DATABASE_URL。"
            "參考 .env.example（本單使用 PostgreSQL 16 + pgvector）。"
        )
    return url


def build_engine(url: str | None = None):
    """建立 SQLAlchemy Engine。"""
    target = url or database_url()
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    if target.startswith("postgresql"):
        # 測試環境用 psycopg 3；無 pgvector 時亦可正常啟動（擴展為選用）
        kwargs["connect_args"] = {"client_encoding": "utf8"}
    return create_engine(target, **kwargs)


engine = build_engine()

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def get_session() -> Session:
    """FastAPI 依賴注入用。"""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
