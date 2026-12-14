"""trace_id 上下文与中间件（纯 ASGI 实现，兼容 SSE 流式响应）。"""

import uuid
from contextvars import ContextVar
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

TRACE_HEADER = "X-Trace-Id"

trace_id: ContextVar[str] = ContextVar("trace_id", default="")


class TraceIdMiddleware:
    """从请求头读取或生成 trace_id，贯穿处理链并回写到响应头。

    使用纯 ASGI 实现而不是 BaseHTTPMiddleware：后者会包裹响应体，
    在 SSE 长连接上带来取消/缓冲问题。
    """

    def __init__(self, app: ASGIApp, header_name: str = TRACE_HEADER) -> None:
        self.app = app
        self.header_name = header_name

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_trace = Headers(scope=scope).get(self.header_name) or uuid.uuid4().hex
        token = trace_id.set(request_trace)
        # 写入 scope["state"]：未捕获异常冒泡到外层 ServerErrorMiddleware 时，
        # contextvar 已 reset，但 request.state 仍可取到 trace，保证 500 响应也能关联。
        state = scope.setdefault("state", {})
        state["trace_id"] = request_trace

        async def send_with_trace(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[self.header_name] = request_trace
            await send(message)

        try:
            await self.app(scope, receive, send_with_trace)
        finally:
            trace_id.reset(token)


__all__: list[Any] = ["TRACE_HEADER", "trace_id", "TraceIdMiddleware"]
