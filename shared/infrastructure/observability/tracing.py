"""trace_id 上下文与中间件。"""

from contextvars import ContextVar

trace_id: ContextVar[str] = ContextVar("trace_id", default="")


class TraceIdMiddleware:
    """从请求头读取或生成 trace_id（待实现）。"""
