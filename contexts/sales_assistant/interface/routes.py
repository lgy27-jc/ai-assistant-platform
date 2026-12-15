"""售前聊天路由，由平台自动挂载到 /api/v1/sales。"""

from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Body, Depends, FastAPI, Request

from contexts.sales_assistant.application.service import SalesService
from contexts.sales_assistant.domain.models import ChatResult, ChatTurn
from contexts.sales_assistant.infrastructure.init_demo import create_demo_tables
from contexts.sales_assistant.interface.dependencies import (
    SalesChat,
    require_sales_demo,
    sales_demo_enabled,
)
from contexts.sales_assistant.interface.schemas import ChatRequest
from shared.common.exception import AppException, InternalError
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.session import get_engine
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.observability.tracing import trace_id
from shared.infrastructure.web import ApiResponse, ok, sse_event, sse_response

logger = get_logger(__name__)


@asynccontextmanager
async def _lifespan(_: FastAPI) -> AsyncIterator[None]:
    if sales_demo_enabled(get_settings()):
        # 售前服务依赖这些会话表；启用售前时必须先建表（dev/prod 的持久化 SQLite 均可）。
        create_demo_tables(get_engine())
        logger.info("sales sqlite tables ready")
    yield


router = APIRouter(lifespan=_lifespan)


def _run(service: SalesService, turn: ChatTurn) -> ChatResult:
    try:
        return service.chat(turn)
    except AppException:
        raise
    except Exception as exc:
        # 保留类型与追踪 ID，避免把外部服务错误或 SQL 参数传到客户端。
        logger.error("sales chat failed", error_type=type(exc).__name__)
        raise InternalError() from None


def _events(service: SalesService, turn: ChatTurn, trace: str) -> Iterator[str]:
    yield sse_event({"traceId": trace}, event="meta")
    try:
        data = _run(service, turn)
    except AppException as exc:
        yield sse_event({"code": exc.code, "message": exc.message, "traceId": trace}, event="error")
        return
    # 只发送已提交的答复。客户端用 done 的最终业务对象替换临时增量文本。
    for offset in range(0, len(data.answer), 24):
        yield sse_event({"text": data.answer[offset : offset + 24]}, event="delta")
    # 本地联调扩展，SSE done.data 正式接口字段由组长确认。
    yield sse_event({"ok": True, "data": data.model_dump(mode="json")}, event="done")


def _wants_sse(accept: str) -> bool:
    for item in accept.lower().split(","):
        mime, *parameters = (part.strip() for part in item.split(";"))
        if mime == "text/event-stream" and not any(
            part in {"q=0", "q=0.0", "q=0.00", "q=0.000"} for part in parameters
        ):
            return True
    return False


@router.post(
    "/chat",
    dependencies=[Depends(require_sales_demo)],
    response_model=ApiResponse[ChatResult],
    responses={
        200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
        404: {"model": ApiResponse[None], "description": "当前环境未启用售前咨询"},
    },
)
def chat(
    request: Request,
    payload: Annotated[
        ChatRequest,
        Body(
            openapi_examples={
                "greeting": {
                    "summary": "首次打招呼",
                    "value": {
                        "conversationId": "swagger-demo-001",
                        "userId": "swagger-visitor-001",
                        "message": "你好",
                    },
                }
            }
        ),
    ],
    service: SalesChat,
):
    """在请求体的 `message` 中填写消息。默认返回 JSON，`Accept: text/event-stream` 返回 SSE。"""
    turn = payload.to_turn()
    if _wants_sse(request.headers.get("accept", "")):
        return sse_response(_events(service, turn, trace_id.get()))
    return ok(_run(service, turn))
