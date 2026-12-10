"""数据库会话（SQLite/MySQL 可切换）。"""

import os
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

DEFAULT_DATABASE_URL = "sqlite:///./ai_assistant.db"

_database_url = os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)
_connect_args = (
    {"check_same_thread": False} if _database_url.startswith("sqlite") else {}
)

engine = create_engine(_database_url, connect_args=_connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI 依赖：产出会话，结束后关闭。"""
    with SessionLocal() as session:
        yield session
