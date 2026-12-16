"""统一响应信封与异常处理。

沿用原项目契约：{ code, message, data, traceId }。
错误码沿用 docs/error-codes.md：
- 40000 参数错误
- 40100 未登录 / 凭证无效
- 40300 无权限
- 40400 资源不存在
- 42200 语义校验失败（含「存在关联数据，无法删除」）
- 50000 内部错误
"""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("admin")

trace_id_var: ContextVar[str] = ContextVar("admin_trace_id", default="")


def new_trace_id() -> str:
    return uuid.uuid4().hex[:8]


def envelope(code: int, message: str, data: Any = None) -> dict[str, Any]:
    return {
        "code": int(code),
        "message": message,
        "data": data,
        "traceId": trace_id_var.get(),
    }


def ok(data: Any = None) -> dict[str, Any]:
    return envelope(0, "ok", data)


class ApiError(Exception):
    """业务异常，携带 HTTP 状态码与业务 code。"""

    def __init__(
        self,
        code: int,
        message: str,
        status_code: int = 400,
        data: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.data = data


def bad_request(message: str) -> ApiError:
    return ApiError(40000, message, 400)


def unauthorized(message: str = "登录已失效，请重新登录") -> ApiError:
    return ApiError(40100, message, 401)


def not_found(message: str = "资源不存在") -> ApiError:
    return ApiError(40400, message, 404)


def conflict(message: str) -> ApiError:
    return ApiError(42200, message, 422)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(exc.code, exc.message, exc.data),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        first = exc.errors()[0] if exc.errors() else {}
        loc = ".".join(str(part) for part in first.get("loc", ()) if part != "body")
        detail = first.get("msg", "参数不合法")
        message = f"参数错误：{loc} {detail}".strip()
        return JSONResponse(status_code=400, content=envelope(40000, message))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            code = 40400
        elif exc.status_code == 401:
            code = 40100
        elif exc.status_code == 403:
            code = 40300
        elif exc.status_code == 405:
            code = 40500
        else:
            code = 40000
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(code, str(exc.detail) or "请求失败"),
        )

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error: %s", exc)
        return JSONResponse(
            status_code=500,
            content=envelope(50000, "服务器内部错误，请稍后重试或查看后端日志"),
        )
