"""全局异常处理：把各种异常统一转换成 `{code, message, data, traceId}`。"""

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from shared.common.exception.base import AppException
from shared.common.exception.codes import ErrorCode
from shared.infrastructure.config import get_settings
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.observability.tracing import TRACE_HEADER, trace_id
from shared.infrastructure.web.response import ApiResponse

logger = get_logger(__name__)

_HTTP_STATUS_TO_CODE = {
    400: ErrorCode.BAD_REQUEST,
    401: ErrorCode.UNAUTHORIZED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.METHOD_NOT_ALLOWED,
    409: ErrorCode.CONFLICT,
    422: ErrorCode.UNPROCESSABLE,
    429: ErrorCode.QUOTA_EXCEEDED,
    503: ErrorCode.LLM_UNAVAILABLE,
}


def _response(
    status_code: int,
    code: int,
    message: str,
    data: Any = None,
    *,
    trace_id_override: str | None = None,
) -> JSONResponse:
    payload = ApiResponse(
        code=int(code),
        message=message,
        data=data,
        traceId=trace_id_override if trace_id_override is not None else trace_id.get(),
    ).model_dump()
    # 必须经过 jsonable_encoder：data 里可能含 datetime / Decimal / BaseModel
    return JSONResponse(status_code=status_code, content=jsonable_encoder(payload))


def register_exception_handlers(app: FastAPI) -> None:
    """注册全部异常处理器；在 `create_app` 中调用。"""

    @app.exception_handler(AppException)
    async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
        logger.warning(
            "app exception",
            path=request.url.path,
            code=exc.code,
            message=exc.message,
        )
        # details 仅 debug 回传，避免泄露内部上下文（需求 12.3）
        data = exc.details if get_settings().debug else None
        return _response(exc.http_status, exc.code, exc.message, data)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        details = [
            {"field": [str(part) for part in error.get("loc", [])], "message": error.get("msg", "")}
            for error in exc.errors()
        ]
        return _response(400, ErrorCode.BAD_REQUEST, "请求参数错误", details)

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = _HTTP_STATUS_TO_CODE.get(
            exc.status_code,
            ErrorCode.INTERNAL if exc.status_code >= 500 else ErrorCode.BAD_REQUEST,
        )
        message = str(exc.detail)
        if exc.status_code == 404 and message == "Not Found":
            message = "接口不存在"
        return _response(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        # 隐藏内部实现细节，仅记录结构化日志供排查。
        # 未捕获异常冒泡到 ServerErrorMiddleware（在 TraceIdMiddleware 外层）时，
        # ContextVar 已 reset，trace 从 scope["state"] 取（TraceIdMiddleware 写入）。
        logger.exception(
            "unhandled exception", path=request.url.path, error=str(exc), trace_id=trace_id.get()
        )
        response_trace = getattr(request.state, "trace_id", "") or trace_id.get()
        response = _response(
            500, ErrorCode.INTERNAL, "系统繁忙，请稍后再试", trace_id_override=response_trace
        )
        if response_trace:
            # 异常绕过 TraceIdMiddleware 的 send_with_trace，这里补回响应头。
            response.headers[TRACE_HEADER] = response_trace
        return response
