"""统一 API 响应（含 traceId）。"""

from typing import Any

from pydantic import BaseModel

from shared.common.exception.codes import ErrorCode
from shared.infrastructure.observability.tracing import trace_id as current_trace_id


class ApiResponse(BaseModel):
    """统一响应体：code / message / data / traceId。"""

    code: int = ErrorCode.SUCCESS
    message: str = "ok"
    data: Any = None
    traceId: str = ""


def ok(data: Any = None, trace_id: str | None = None) -> ApiResponse:
    """构造成功响应；未显式传入 trace_id 时从当前上下文获取。"""
    return ApiResponse(
        code=ErrorCode.SUCCESS,
        message="ok",
        data=data,
        traceId=trace_id if trace_id is not None else current_trace_id.get(),
    )
