"""统一 API 响应（含 traceId）。"""

from typing import Any


class ApiResponse:
    """统一响应体（待补充字段）。"""


def ok(data: Any = None, trace_id: str | None = None) -> ApiResponse:
    """构造成功响应（待实现）。"""
    raise NotImplementedError
