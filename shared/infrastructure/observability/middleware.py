"""请求访问日志中间件（纯 ASGI）。"""

import time
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.observability.tracing import trace_id

logger = get_logger(__name__)


class RequestLogMiddleware:
    """记录 method / path / status / durationMs，便于组员排查联调问题。"""

    def __init__(self, app: ASGIApp, *, skip_paths: tuple[str, ...] = ("/health",)) -> None:
        self.app = app
        self.skip_paths = skip_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        if path in self.skip_paths:
            await self.app(scope, receive, send)
            return

        started = time.perf_counter()
        status: dict[str, Any] = {"code": 0}
        query = (scope.get("query_string") or b"").decode("utf-8", "replace")

        async def send_with_status(message: Message) -> None:
            if message["type"] == "http.response.start":
                status["code"] = message.get("status", 0)
            await send(message)

        try:
            await self.app(scope, receive, send_with_status)
        finally:
            logger.info(
                "http request",
                method=scope.get("method", ""),
                path=path,
                status=status["code"],
                durationMs=round((time.perf_counter() - started) * 1000, 2),
                traceId=trace_id.get(),
                client=(scope.get("client") or ("", 0))[0],
                query=query,
            )


__all__ = ["RequestLogMiddleware"]
