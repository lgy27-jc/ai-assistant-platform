"""Server-Sent Events（SSE）统一封装。

事件协议（前端只写一次解析器）：

    event: meta   -> {"traceId": "...", "practiceId": "..."}
    event: delta  -> {"text": "增量文本"}
    event: done   -> {"ok": true}
    event: error  -> {"code": 50001, "message": "..."}

用法：

```python
from shared.infrastructure.web.sse import sse_response, sse_event

def stream():
    yield sse_event({"traceId": ...}, event="meta")
    for chunk in llm.stream(prompt):
        yield sse_event({"text": chunk}, event="delta")
    yield sse_event({"ok": True}, event="done")

return sse_response(stream())
```
"""

import logging
from collections.abc import Callable, Generator, Iterable, Iterator
from typing import Any, TypeVar

from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from shared.common.exception import AppException, InternalError
from shared.common.util.json_util import dumps
from shared.infrastructure.observability.tracing import trace_id

logger = logging.getLogger(__name__)
T = TypeVar("T")

_SSE_HEADERS = {
    "Cache-Control": "no-cache, no-transform",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",  # Nginx 关闭缓冲
}


def sse_event(data: Any, *, event: str | None = None, event_id: str | None = None) -> str:
    """构造一条 SSE 消息（已包含结尾空行）。"""
    lines: list[str] = []
    if event:
        lines.append(f"event: {event}")
    if event_id:
        lines.append(f"id: {event_id}")
    payload = data if isinstance(data, str) else dumps(data)
    for line in str(payload).replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        lines.append(f"data: {line}")
    return "\n".join(lines) + "\n\n"


def sse_response(
    events: Iterable[str] | Iterable[dict[str, Any]],
    *,
    ping_interval: float | None = None,  # 预留：需要在生成器内自行插入心跳
) -> StreamingResponse:
    """把同步生成器包装成 `text/event-stream` 响应；异常会转成 error 事件。"""

    def _wrapped() -> Iterable[str]:
        try:
            for item in events:
                yield item if isinstance(item, str) else sse_event(item)
        except Exception as exc:  # noqa: BLE001 - 流式接口不能把异常抛给 ASGI
            logger.exception("sse stream failed", exc_info=exc)
            yield sse_event(
                {"code": 50001, "message": "智能服务中断，请稍后重试", "traceId": trace_id.get()},
                event="error",
            )

    return StreamingResponse(_wrapped(), media_type="text/event-stream", headers=_SSE_HEADERS)


def wants_sse(accept: str) -> bool:
    for item in accept.lower().split(","):
        mime, *parameters = (part.strip() for part in item.split(";"))
        if mime == "text/event-stream" and not any(
            part in {"q=0", "q=0.0", "q=0.00", "q=0.000"} for part in parameters
        ):
            return True
    return False


def chat_events(
    reply: Generator[str, None, T], serialize: Callable[[T], BaseModel], trace: str
) -> Iterator[str]:
    """即时转发正文。回执提交后补齐固定话术、表单确认等非模型生成的部分。"""
    yield sse_event({"traceId": trace}, event="meta")
    sent = ""
    try:
        while True:
            try:
                text = next(reply)
            except StopIteration as end:
                data = serialize(end.value).model_dump(mode="json")
                break
            if text:
                sent += text
                yield sse_event({"text": text}, event="delta")
        answer = data["answer"]
        if not answer.startswith(sent):
            raise InternalError()
        for offset in range(len(sent), len(answer), 8):
            yield sse_event({"text": answer[offset : offset + 8]}, event="delta")
        yield sse_event({"ok": True, "data": data}, event="done")
    except Exception as exc:
        if not isinstance(exc, AppException):
            logger.error("chat stream failed: %s", type(exc).__name__)
            exc = InternalError()
        yield sse_event({"code": exc.code, "message": exc.message, "traceId": trace}, event="error")
    finally:
        reply.close()
