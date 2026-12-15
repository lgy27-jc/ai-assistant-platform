"""售前聊天路由，由平台自动挂载到 /api/v1/sales。"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import APIRouter, Body, FastAPI, Request

from contexts.sales_assistant.application.service import SalesService
from contexts.sales_assistant.domain.models import ChatResult, ChatTurn
from contexts.sales_assistant.infrastructure.init_demo import create_demo_tables
from contexts.sales_assistant.interface.dependencies import (
    SalesChat,
    sales_demo_enabled,
)
from contexts.sales_assistant.interface.schemas import ChatRequest
from shared.common.exception import AppException, InternalError
from shared.infrastructure.config import get_settings
from shared.infrastructure.db.session import get_engine
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.observability.tracing import trace_id
from shared.infrastructure.web import ApiResponse, ok, sse_response
from shared.infrastructure.web.sse import chat_events, wants_sse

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


@router.post(
    "/chat",
    response_model=ApiResponse[ChatResult],
    responses={
        200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}},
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
                        "conversationId": "swagger-consultation-001",
                        "userId": "swagger-visitor-001",
                        "message": "你好",
                    },
                }
            }
        ),
    ],
    service: SalesChat,
):
    """普通聊天使用 `message`，默认返回 JSON，`Accept: text/event-stream` 返回 SSE。

    提交留资时将 `message` 固定为「提交联系方式」，联系方式仅填写在 `leadForm` 中。
    姓名必填，手机号与微信号至少一项，可同时填写。留资和 `selection` 不能一起提交。
    """
    turn = payload.to_turn()
    if wants_sse(request.headers.get("accept", "")):
        return sse_response(
            chat_events(service.chat_stream(turn), lambda data: data, trace_id.get())
        )
    return ok(_run(service, turn))
