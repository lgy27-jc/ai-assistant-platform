"""数据库连接与会话。

- 直连原项目的 SQLite（默认 ai-assistant-platform/ai_assistant.db）；
- 通过 busy_timeout 缓解与原服务并发写入时的 database is locked；
- 提供「实际存在的列」内省：原项目模型可能领先于本地库结构
  （例如当前库 practice_answer 表缺少 rubric_result 列），后台按实际列工作，
  不会因此查询失败，也不会修改原库结构。
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings

settings = get_settings()

engine: Engine = create_engine(
    settings.database_url,
    future=True,
    pool_pre_ping=True,
    connect_args={
        "check_same_thread": False,
        "timeout": settings.db_busy_timeout_ms / 1000,
    },
)

if settings.database_url.startswith("sqlite"):

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        cursor.execute(f"PRAGMA busy_timeout={int(settings.db_busy_timeout_ms)}")
        cursor.close()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@lru_cache
def _inspector_columns() -> dict[str, set[str]]:
    """一次性缓存所有表的实际列名。"""
    inspector = inspect(engine)
    result: dict[str, set[str]] = {}
    for table_name in inspector.get_table_names():
        result[table_name] = {column["name"] for column in inspector.get_columns(table_name)}
    return result


def existing_columns(table_name: str) -> set[str]:
    return _inspector_columns().get(table_name, set())


def table_exists(table_name: str) -> bool:
    return table_name in _inspector_columns()


def clear_schema_cache() -> None:
    _inspector_columns.cache_clear()
