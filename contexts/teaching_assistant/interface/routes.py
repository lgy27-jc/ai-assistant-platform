"""智能助教路由（挂载前缀 `/api/v1/teaching`，由 `api/routes` 统一添加）。

契约：`docs/api-contract.md` §2。四个端点：
- `POST /ask`                       提问
- `GET  /conversations`             会话列表（分页）
- `GET  /conversations/{id}`        会话消息（分页）
- `DELETE /conversations/{id}`      删除会话

另外提供一个**非契约**的内部试用页面 `GET /ui`（不进 OpenAPI），
给组内同学在浏览器里直接对话；前端接完后可以整个删掉，不影响契约。
"""

from pathlib import Path

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from shared.infrastructure.web import ApiResponse, PageQuery, ok, page_params

from .dependencies import ServiceDep
from .schemas import (
    AskData,
    AskRequest,
    ConversationListData,
    DeleteData,
    MessageListData,
)

router = APIRouter()

_WEB_PAGE = Path(__file__).resolve().parent / "web" / "index.html"


@router.get("/ui", include_in_schema=False, summary="答疑小助手页面（内部试用）")
def ui() -> FileResponse:
    return FileResponse(_WEB_PAGE)


@router.post("/ask", response_model=ApiResponse[AskData], summary="向助教提问")
def ask(payload: AskRequest, service: ServiceDep) -> ApiResponse[AskData]:
    data = service.ask(
        student_id=payload.studentId,
        question=payload.question,
        conversation_id=payload.conversationId,
    )
    return ok(AskData(**data))


@router.get(
    "/conversations",
    response_model=ApiResponse[ConversationListData],
    summary="助教会话列表",
)
def list_conversations(
    service: ServiceDep,
    studentId: str = Query(..., min_length=1, max_length=64, description="学员 ID"),
    params: PageQuery = Depends(page_params),
) -> ApiResponse[ConversationListData]:
    data = service.list_conversations(
        student_id=studentId, page=params.page, page_size=params.pageSize
    )
    return ok(ConversationListData(**data))


@router.get(
    "/conversations/{conversationId}",
    response_model=ApiResponse[MessageListData],
    summary="单个会话的消息",
)
def get_conversation(
    conversationId: str,
    service: ServiceDep,
    studentId: str = Query(..., min_length=1, max_length=64, description="学员 ID"),
    params: PageQuery = Depends(page_params),
) -> ApiResponse[MessageListData]:
    data = service.get_conversation(
        conversation_id=conversationId,
        student_id=studentId,
        page=params.page,
        page_size=params.pageSize,
    )
    return ok(MessageListData(**data))


@router.delete(
    "/conversations/{conversationId}",
    response_model=ApiResponse[DeleteData],
    summary="删除会话",
)
def delete_conversation(
    conversationId: str,
    service: ServiceDep,
    studentId: str = Query(..., min_length=1, max_length=64, description="学员 ID"),
) -> ApiResponse[DeleteData]:
    data = service.delete_conversation(
        conversation_id=conversationId, student_id=studentId
    )
    return ok(DeleteData(**data))
