"""智能助教路由（挂载前缀 `/api/v1/teaching`，由 `api/routes` 统一添加）。

契约：`docs/api-contract.md` §2。四个端点：
- `POST /ask`                       提问
- `GET  /conversations`             会话列表（分页）
- `GET  /conversations/{id}`        会话消息（分页）
- `DELETE /conversations/{id}`      删除会话

**身份**：四个端点都走 `shared.infrastructure.auth.dependencies` 的
`get_identity` / `resolve_student_id`（与练习、学情同一份实现，不复制第二份）。
匿名 → 401/40100；body/query 里的 `studentId` 只做一致性校验，与 token 不一致 →
403/40300；一致或不传 → 以 token 身份取数。因此 `studentId` 从必填改为可选，
旧调用照旧可用，但改 query 越权读别人的会话这条路被堵死。

另外提供一个**非契约**的内部试用页面 `GET /ui`（不进 OpenAPI），
给组内同学在浏览器里直接对话；前端接完后可以整个删掉，不影响契约。

**对外字段名只出现在本层**：应用服务返回领域对象（snake_case），
这里负责翻译成 `schemas` 里的响应模型。契约改字段时只需要动这一处。
"""

from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from starlette.staticfiles import StaticFiles

from shared.common.util.time_util import to_api_time
from shared.infrastructure.auth.dependencies import get_identity, resolve_student_id
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from shared.infrastructure.observability.tracing import trace_id
from shared.infrastructure.web import ApiResponse, PageQuery, ok, page_params, sse_response
from shared.infrastructure.web.sse import chat_events, wants_sse

from ..domain.models import AnswerResult, MessageRecord, SourceRef
from ..infrastructure.warmup import start_warm_up
from ..infrastructure.warmup import status as warmup_status
from .dependencies import ServiceDep
from .schemas import (
    AskData,
    AskRequest,
    ConversationItem,
    ConversationListData,
    DeleteData,
    MessageItem,
    MessageListData,
    SourceItem,
)

router = APIRouter()

# `studentId` 从必填放宽为可选：身份以 token 为准，旧调用传了只做一致性校验。
# `pattern=r"\S"` 是为了继续挡掉纯空格（`min_length=1` 挡不住），仍是 400/40000——
# 空白身份不能被静默当成"没传"，那会变成"默默用 token 身份"掩盖前端 bug。
ClaimedStudentId = Annotated[
    str | None,
    Query(
        min_length=1,
        max_length=64,
        pattern=r"\S",
        description="学员 ID（兼容旧调用）：须与登录身份一致，不传则取 token 身份",
    ),
]

_WEB_PAGE = Path(__file__).resolve().parent / "web" / "index.html"

# 平台前端（免构建的静态 SPA）。挂在 `/preview` 下，由后端**同源**托管。
# 为什么不另起 `http.server 5173`：那要求用户多开一个进程，Mac/Linux 上按 Ctrl+C
# 还会留下孤儿；更要命的是前端 `config.js` 把 API 地址钉死在 `:8000`，后端一换端口
# （README 排障表恰好建议过换端口）页面就「能打开但一句话都问不出来」。
# 同源托管后 `site.origin` 就是真实端口，换端口自动跟随，也不需要第二个进程。
_FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend"

# **为什么不用 `router.mount(...)`**：Mount 在 `include_router(prefix=...)` 下依赖
# FastAPI/Starlette 版本。实测 fastapi 0.115.0 + starlette 0.38.6（`requirements.txt`
# 允许的最低版本）上，子 router 的 Mount 不会被加上前缀，而是**整块静默消失**——
# `/preview/*` 和 `/api/v1/teaching/preview/*` 全部 404，启动与其它接口都正常，
# 只有这一个路径不存在。0.162 上同一个 Mount 却正常，因为新版把 include 重写成了
# `_IncludedRouter` 懒包含。测试一直绿是因为只在新版跑过。
# 换成普通 APIRoute：`include_router` 给 APIRoute 加前缀是所有版本都支持的老行为。
_PREVIEW_FILES = (
    StaticFiles(directory=str(_FRONTEND_DIR), html=True) if _FRONTEND_DIR.is_dir() else None
)


@router.get("/preview", include_in_schema=False)
def preview_root(request: Request) -> RedirectResponse:
    """补一个 `/preview` → `/preview/` 的跳转，替代原来 Mount 自带的行为。"""
    return RedirectResponse(request.url.path + "/", status_code=307)


@router.get("/preview/{path:path}", include_in_schema=False)
async def preview_asset(request: Request, path: str = "") -> Response:
    """平台前端的静态文件，由后端同源托管（`/ui` 跳到这里）。

    用 `StaticFiles.get_response` 而不是自己读文件：路径穿越防护、`ETag` /
    `Last-Modified` / `Content-Type` 都由它处理，这里只负责把空路径补成 `index.html`。
    """
    if _PREVIEW_FILES is None:
        # 与 `/ui` 同一句人话：部署时漏拷 frontend/，要说清缺哪个目录
        raise HTTPException(
            status_code=503,
            detail=f"找不到前端目录 {_FRONTEND_DIR}，接口仍然可用，但试用页打不开。",
        )
    return await _PREVIEW_FILES.get_response(path or "index.html", request.scope)


def _api_time(value: datetime) -> str:
    """领域时间（naive UTC，表中 NOT NULL）→ `2026-12-10T12:00:00+08:00`。"""
    return cast(str, to_api_time(value))


def _source_item(ref: SourceRef) -> SourceItem:
    """溯源条目：固定 4 字段，分数保留 4 位小数（与落库时一致）。"""
    return SourceItem(
        chapterId=ref.chapter_id,
        chapterTitle=ref.chapter_title,
        headingPath=ref.heading_path,
        score=round(float(ref.score), 4),
    )


def _stored_sources(raw: list[dict[str, object]] | None) -> list[SourceItem] | None:
    """库里存的 sources（契约形状 JSON）→ 响应模型。

    早期 seed 脚本手工拼过缺 `chapterTitle` / `score` 的数据，缺字段时补空值，
    不让整个会话详情 500；四个字段本身仍然固定出现。
    """
    if raw is None:
        return None
    return [
        SourceItem(
            chapterId=str(item.get("chapterId") or ""),
            chapterTitle=str(item.get("chapterTitle") or ""),
            headingPath=str(item.get("headingPath") or ""),
            score=float(item.get("score") or 0.0),
        )
        for item in raw
    ]


def _message_item(record: MessageRecord) -> MessageItem:
    return MessageItem(
        messageId=record.message_id,
        role=record.role,
        message=record.message,
        sources=_stored_sources(record.sources),
        createTime=_api_time(record.create_time),
    )


@router.get("/ui", include_in_schema=False, summary="答疑小助手页面（内部试用）")
def ui() -> Response:
    """返回跳转页，并顺手把预热排到后台线程。

    `index.html` 只有几十字节，作用是「触发预热 + 跳到 `/preview/`」。跳转用的是
    相对路径，所以端口变了、换机器、换路由前缀都不用改它（原来这里写死了
    `:5173`，后端一换端口就变成死链）。

    预热挂在页面而不是第一问，是因为首次加载要 20~90 秒（见 `warmup.py`），
    提前排上后用户进入页面不用等。前端不锁输入框：用户可先输入，提交首问时
    仍未就绪才显示「正在准备课件…」并轮询。页面本身不受影响：异常只会记日志，
    不会让页面打不开。
    `start_warm_up` 立刻返回，所以这里不需要 BackgroundTasks——占着线程池
    等 60 秒反而会挤掉同期的其它请求。
    """
    start_warm_up()
    if not _FRONTEND_DIR.is_dir():
        # 部署时漏拷前端：跳到 /preview 只会得到 404，等于又留了个「看不出原因」
        # 的死胡同。直说缺哪个目录。
        return HTMLResponse(
            f"<meta charset='utf-8'><h1>前端目录缺失</h1>"
            f"<p>找不到 <code>{_FRONTEND_DIR}</code>，接口仍然可用，"
            f"但试用页打不开。</p>",
            status_code=503,
        )
    return FileResponse(_WEB_PAGE)


@router.get("/warmup", include_in_schema=False, summary="预热状态（进入页面时查询、首问等待时轮询）")
def warmup_state() -> ApiResponse[Any]:
    """首次进入助教页时查询一次，提交首问仍需等待时再轮询：模型还要加载多久。

    **空闲时顺手触发一次**：首次查询或轮询可能早于 `/ui` 排上的预热到达，
    这里兜一下，页面不会因为时序问题一直以为没在预热。
    """
    start_warm_up()
    return ok(warmup_status())


def _ask_data(result: AnswerResult) -> AskData:
    return AskData(
        conversationId=result.conversation_id,
        answer=result.answer,
        sources=[_source_item(ref) for ref in result.sources],
    )


@router.post(
    "/ask",
    response_model=ApiResponse[AskData],
    summary="向助教提问",
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
def ask(
    request: Request,
    payload: AskRequest,
    service: ServiceDep,
    identity: MbzIdentity = Depends(get_identity),
) -> ApiResponse[AskData] | Response:
    """默认返回 JSON。请求 text/event-stream 时逐段返回正文，最终回执附课件出处。"""
    student_id = resolve_student_id(identity, payload.studentId)
    if wants_sse(request.headers.get("accept", "")):
        reply = service.ask_stream(
            student_id=student_id, question=payload.question, conversation_id=payload.conversationId
        )
        return sse_response(chat_events(reply, _ask_data, trace_id.get()))
    result = service.ask(
        student_id=student_id, question=payload.question, conversation_id=payload.conversationId
    )
    return ok(_ask_data(result))


@router.get(
    "/conversations",
    response_model=ApiResponse[ConversationListData],
    summary="助教会话列表",
)
def list_conversations(
    service: ServiceDep,
    studentId: ClaimedStudentId = None,
    params: PageQuery = Depends(page_params),
    identity: MbzIdentity = Depends(get_identity),
) -> ApiResponse[ConversationListData]:
    page = service.list_conversations(
        student_id=resolve_student_id(identity, studentId),
        page=params.page,
        page_size=params.pageSize,
    )
    return ok(
        ConversationListData(
            items=[
                ConversationItem(
                    conversationId=item.conversation_id,
                    lastMessage=item.last_message,
                    messageCount=item.message_count,
                    updatedAt=_api_time(item.updated_at),
                )
                for item in page.items
            ],
            total=page.total,
            page=page.page,
            pageSize=page.page_size,
        )
    )


@router.get(
    "/conversations/{conversationId}",
    response_model=ApiResponse[MessageListData],
    summary="单个会话的消息",
)
def get_conversation(
    conversationId: str,
    service: ServiceDep,
    studentId: ClaimedStudentId = None,
    params: PageQuery = Depends(page_params),
    identity: MbzIdentity = Depends(get_identity),
) -> ApiResponse[MessageListData]:
    messages, total = service.get_conversation(
        conversation_id=conversationId,
        student_id=resolve_student_id(identity, studentId),
        page=params.page,
        page_size=params.pageSize,
    )
    return ok(
        MessageListData(
            items=[_message_item(record) for record in messages],
            total=total,
            page=params.page,
            pageSize=params.pageSize,
        )
    )


@router.delete(
    "/conversations/{conversationId}",
    response_model=ApiResponse[DeleteData],
    summary="删除会话",
)
def delete_conversation(
    conversationId: str,
    service: ServiceDep,
    studentId: ClaimedStudentId = None,
    identity: MbzIdentity = Depends(get_identity),
) -> ApiResponse[DeleteData]:
    service.delete_conversation(
        conversation_id=conversationId,
        student_id=resolve_student_id(identity, studentId),
    )
    return ok(DeleteData(conversationId=conversationId, deleted=True))
