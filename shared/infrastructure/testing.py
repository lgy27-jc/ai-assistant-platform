"""测试辅助（仅供 pytest / 脚本使用，不属于生产 API）。"""

from typing import Any

from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import StaticPool

from shared.infrastructure.config import get_settings
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.session import reset_engine
from shared.infrastructure.dependencies import reset_llm_cache, reset_memory
from shared.infrastructure.embeddings import clear_embedding_cache
from shared.infrastructure.vectorstore import clear_client_cache


def build_test_engine(url: str = "sqlite://") -> Engine:
    """内存 SQLite engine（同一连接，跨 session 可见）+ 建全部表。"""
    import shared.infrastructure.db.models  # noqa: F401  注册全部表

    kwargs: dict[str, Any] = {
        "connect_args": {"check_same_thread": False},
        "poolclass": StaticPool,
        "future": True,
    }
    engine = create_engine(url, **kwargs)
    Base.metadata.create_all(engine)
    return engine


def reset_caches() -> None:
    """重置全局单例缓存，供测试用例之间隔离。"""
    get_settings.cache_clear()
    clear_embedding_cache()
    clear_client_cache()
    reset_llm_cache()
    reset_memory()


def reset_all() -> None:
    """测试收尾：缓存 + engine 全部释放。"""
    reset_caches()
    reset_engine()
