"""FastAPI 依赖注入快捷入口（组员在 interface/dependencies.py 中直接复用）。

推荐写法（类型别名，读起来最省事）：

```python
from shared.infrastructure.dependencies import DbSession, LLM, Memory

def chat(payload: ChatRequest, db: DbSession, llm: LLM, memory: Memory):
    ...
```

测试统一覆盖 `db_dep` / `llm_dep` / `lazy_llm_dep`（见 `tests/conftest.py`）。
批改走 `LazyLLMDep`；只覆盖 `llm_dep` 不会影响它，领域代码不要 new 具体实现。
"""

import threading
from collections.abc import Callable, Iterator
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.orm import Session

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.db.session import get_session
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.memory.in_memory import InMemoryStore
from shared.infrastructure.memory.port import MemoryPort

_llm_singleton: LLMPort | None = None
_llm_lock = threading.Lock()
_memory_singleton = InMemoryStore()


def settings_dep() -> Settings:
    return get_settings()


def db_dep() -> Iterator[Session]:
    """数据库会话（不自动 commit，成功路径请显式 commit）。"""
    yield from get_session()


def llm_dep() -> LLMPort:
    """进程内单例 LLM（避免每个请求重新构造客户端）；测试可整体 override。"""
    global _llm_singleton
    if _llm_singleton is None:
        with _llm_lock:
            if _llm_singleton is None:
                _llm_singleton = get_llm(get_settings())
    return _llm_singleton


class LazyLLM:
    """按需初始化 LLM 的包装器。

    学情等可能不需要模型的用例先拿 LazyLLM，只有真正要解释时才调用
    get()；模型未配置/初始化失败会在这里抛 LLMUnavailableError，
    由调用方决定是否降级为模板。不得在 get() 里自动切换 Fake。
    """

    def __init__(self, loader: Callable[[], LLMPort]) -> None:
        self._loader = loader
        self._client: LLMPort | None = None

    def get(self) -> LLMPort:
        if self._client is None:
            self._client = self._loader()
        return self._client


def lazy_llm_dep() -> LazyLLM:
    """懒加载依赖：请求进入时不初始化模型，调用 get() 才初始化。"""
    return LazyLLM(llm_dep)


def memory_dep() -> MemoryPort:
    """进程内共享记忆（售前多轮会话状态）；key 请带上下文前缀。"""
    return _memory_singleton


def embeddings_dep() -> Any:
    """向量化对象（BGE-M3 / Fake 由配置决定）。"""
    return get_embeddings()


def reset_llm_cache() -> None:
    """清空 LLM 单例（测试或切换 provider 时调用）。"""
    global _llm_singleton
    with _llm_lock:
        _llm_singleton = None


def reset_memory() -> None:
    """清空进程内记忆（测试隔离）。"""
    global _memory_singleton
    _memory_singleton = InMemoryStore()


DbSession = Annotated[Session, Depends(db_dep)]
AppSettings = Annotated[Settings, Depends(settings_dep)]
LLM = Annotated[LLMPort, Depends(llm_dep)]
LazyLLMDep = Annotated[LazyLLM, Depends(lazy_llm_dep)]
Memory = Annotated[MemoryPort, Depends(memory_dep)]
Embeddings = Annotated[Any, Depends(embeddings_dep)]

__all__ = [
    "settings_dep",
    "db_dep",
    "llm_dep",
    "lazy_llm_dep",
    "memory_dep",
    "embeddings_dep",
    "reset_llm_cache",
    "reset_memory",
    "DbSession",
    "AppSettings",
    "LLM",
    "LazyLLM",
    "LazyLLMDep",
    "Memory",
    "Embeddings",
]
