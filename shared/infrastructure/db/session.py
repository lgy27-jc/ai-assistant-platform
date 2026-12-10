"""数据库会话（SQLite / MySQL 可切换，引擎懒加载）。

为什么懒加载：测试需要在**导入后**把 DATABASE_URL 指向临时库/内存库；
如果在模块导入时就建 engine，环境变量与 `Settings` 覆盖都会失效。
"""

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from shared.infrastructure.config import Settings, get_settings

_lock = threading.RLock()
_engine: Engine | None = None
_engine_url: str | None = None
_session_factory: sessionmaker[Session] | None = None


def _build_engine(settings: Settings) -> Engine:
    url = settings.database_url
    kwargs: dict = {"echo": settings.db_echo, "future": True, "pool_pre_ping": True}

    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if ":memory:" in url or url.rstrip("/") in {"sqlite:", "sqlite://"}:
            kwargs["poolclass"] = StaticPool
    else:
        # MySQL 等网络库：定期回收连接，避免 wait_timeout 断链
        kwargs["pool_recycle"] = 1800

    return create_engine(url, **kwargs)


def get_engine() -> Engine:
    """返回进程内 engine；DATABASE_URL 变化时自动重建（便于测试）。"""
    global _engine, _engine_url, _session_factory
    with _lock:
        settings = get_settings()
        if _engine is None or _engine_url != settings.database_url:
            if _engine is not None:
                _engine.dispose()
            _engine = _build_engine(settings)
            _engine_url = settings.database_url
            _session_factory = None
        return _engine


def get_session_factory() -> sessionmaker[Session]:
    """返回 session 工厂（与 engine 同生共死）。"""
    global _session_factory
    with _lock:
        if _session_factory is None:
            _session_factory = sessionmaker(
                bind=get_engine(), autoflush=False, expire_on_commit=False
            )
        return _session_factory


def get_session() -> Iterator[Session]:
    """FastAPI 依赖：产出会话，异常时回滚，结束后关闭。

    注意：**不会自动 commit**，业务代码需要在成功路径显式 commit
    （或用 `session_scope()`）。
    """
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """脚本/仓储内部使用的事务边界：成功 commit，异常 rollback。"""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def create_all(bind: Engine | None = None) -> None:
    """开发/测试便利函数：按已导入的模型建表（生产用 Alembic）。"""
    import shared.infrastructure.db.models  # noqa: F401  确保模型注册到 Base.metadata
    from shared.infrastructure.db.base import Base

    Base.metadata.create_all(bind=bind or get_engine())


def drop_all(bind: Engine | None = None) -> None:
    """删除全部表（仅开发/测试；`python -m api.init_db --reset` 使用）。"""
    import shared.infrastructure.db.models  # noqa: F401
    from shared.infrastructure.db.base import Base

    Base.metadata.drop_all(bind=bind or get_engine())


def reset_engine() -> None:
    """释放并清空 engine 缓存（测试或切换 DATABASE_URL 时调用）。"""
    global _engine, _engine_url, _session_factory
    with _lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
        _engine_url = None
        _session_factory = None


def check_database() -> bool:
    """健康检查用：执行 `SELECT 1`，失败返回 False。"""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:  # pragma: no cover - 依赖具体数据库错误
        return False
