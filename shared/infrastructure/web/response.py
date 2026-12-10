"""统一 API 响应：`{code, message, data, traceId}`。

泛型写法便于声明 `response_model=ApiResponse[XxxData]`，前端可由 OpenAPI 生成类型。
"""

from typing import Any, Generic, TypeVar

from pydantic import BaseModel

from shared.common.exception.codes import ErrorCode
from shared.infrastructure.observability.tracing import trace_id as current_trace_id

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一响应体。"""

    code: int = ErrorCode.SUCCESS
    message: str = "ok"
    data: T | None = None
    traceId: str = ""


def ok(data: Any = None, trace_id: str | None = None) -> ApiResponse[Any]:
    """构造成功响应；未显式传入 trace_id 时从当前上下文获取。"""
    return ApiResponse(
        code=ErrorCode.SUCCESS,
        message="ok",
        data=data,
        traceId=trace_id if trace_id is not None else current_trace_id.get(),
    )


def fail(
    code: int,
    message: str,
    data: Any = None,
    trace_id: str | None = None,
) -> ApiResponse[Any]:
    """构造失败响应，供异常处理器与显式业务失败复用。"""
    return ApiResponse(
        code=int(code),
        message=message,
        data=data,
        traceId=trace_id if trace_id is not None else current_trace_id.get(),
    )
