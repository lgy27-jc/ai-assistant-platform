"""按业务上下文隔离的工具注册表（为 Function Calling 预留）。"""

from collections.abc import Callable
from typing import Any


class ToolRegistry:
    """以 ``namespace`` 隔离不同上下文可调用的工具。"""

    def __init__(self) -> None:
        self._tools: dict[str, dict[str, Callable[..., Any]]] = {}

    def register(
        self,
        namespace: str,
        name: str | None = None,
        func: Callable[..., Any] | None = None,
    ) -> Callable[..., Any]:
        """注册工具；既支持 ``register(ns, name, func)``，也支持装饰器用法。"""

        def _decorate(target: Callable[..., Any]) -> Callable[..., Any]:
            self._tools.setdefault(namespace, {})[name or target.__name__] = target
            return target

        if func is not None:
            return _decorate(func)
        return _decorate

    def get(self, namespace: str, name: str) -> Callable[..., Any] | None:
        return self._tools.get(namespace, {}).get(name)

    def list(self, namespace: str) -> list[str]:
        return sorted(self._tools.get(namespace, {}))

    def unregister(self, namespace: str, name: str) -> None:
        self._tools.get(namespace, {}).pop(name, None)
