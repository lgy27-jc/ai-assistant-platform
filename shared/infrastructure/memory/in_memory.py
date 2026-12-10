"""进程内记忆存储：KV + 秒级 TTL，线程安全。"""

import threading
import time
from typing import Any

from shared.infrastructure.memory.port import MemoryPort


class InMemoryStore(MemoryPort):
    """基于字典的实现；过期条目在读取时惰性清理。"""

    def __init__(self) -> None:
        self._data: dict[str, tuple[Any, float | None]] = {}
        self._lock = threading.RLock()

    def set(self, key: str, value: str, ttl: int | None = None) -> None:
        expires_at = time.monotonic() + ttl if ttl is not None and ttl > 0 else None
        with self._lock:
            self._data[key] = (value, expires_at)

    def get(self, key: str) -> str | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            value, expires_at = entry
            if expires_at is not None and time.monotonic() >= expires_at:
                del self._data[key]
                return None
            return value

    def delete(self, key: str) -> None:
        with self._lock:
            self._data.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
