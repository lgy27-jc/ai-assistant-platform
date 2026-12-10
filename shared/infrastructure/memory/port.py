"""记忆存储端口（set/get/delete + TTL）。"""

from typing import Protocol


class MemoryPort(Protocol):
    def set(self, key: str, value: str, ttl: int | None = None) -> None: ...

    def get(self, key: str) -> str | None: ...

    def delete(self, key: str) -> None: ...
