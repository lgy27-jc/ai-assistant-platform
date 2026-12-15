"""LLM JSON 输出辅助：解析 + 校验 + 重试一次（需求 ACC-012）。

所有需要「让模型返回结构化 JSON」的领域（意图分类、出题、批改、归因）都走这里，
不要在各自领域里重复写解析与重试。

用法：

```python
from pydantic import BaseModel
from shared.infrastructure.llm.json_chat import chat_json

class Intent(BaseModel):
    intent: str

data = chat_json(llm, prompt, schema=Intent)   # 解析失败返回 None
if data is None:
    ...  # 降级
```
"""

import logging
from collections.abc import Callable, Generator
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from shared.common.exception import LLMUnavailableError
from shared.common.util.json_util import extract_json
from shared.infrastructure.llm.port import LLMPort

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_JSON_INSTRUCTION = (
    "你必须只输出一个合法 JSON，不要输出解释、前后缀或 Markdown 代码块标记。"
)


def _compose_system(system: str | None) -> str:
    if not system:
        return _JSON_INSTRUCTION
    return f"{system}\n\n{_JSON_INSTRUCTION}"


def stream_json(
    llm: LLMPort,
    prompt: str,
    *,
    system: str,
    schema: type[T],
    preview: Callable[[str], str],
) -> Generator[str, None, T | None]:
    """只放行调用方核准的正文前缀。完整对象仍需通过 schema 校验。"""
    raw = ""
    sent = ""
    for chunk in llm.stream(prompt, system=_compose_system(system)):
        raw += chunk
        prefix = preview(raw)
        if len(prefix) > len(sent) and prefix.startswith(sent):
            yield prefix[len(sent):]
            sent = prefix
    try:
        return schema.model_validate(extract_json(raw))
    except ValidationError:
        if sent:
            raise LLMUnavailableError() from None
        # 与 chat_json 共用一次格式纠正预算。已经发出正文时不可拼接新的回答。
        return chat_json(
            llm,
            prompt + "\n\n【纠正】上一次输出格式错误。请严格按约定输出一个合法 JSON 对象。",
            system=system,
            schema=schema,
            retries=0,
        )


def chat_json(
    llm: LLMPort,
    prompt: str,
    *,
    system: str | None = None,
    schema: type[T] | None = None,
    retries: int = 1,
    temperature: float | None = None,
    logger_: logging.Logger | None = None,
    **kwargs: Any,
) -> T | Any | None:
    """调用 LLM 并返回解析后的 JSON；失败重试 `retries` 次，最终失败返回 None。

    :param schema: 可选 Pydantic 模型，校验通过时返回模型实例。
    :param retries: 额外重试次数（默认 1，符合 ACC-012「重试一次」）。
    """
    value, _ = chat_json_meta(
        llm, prompt, system=system, schema=schema, retries=retries,
        temperature=temperature, logger_=logger_, **kwargs,
    )
    return value


def chat_json_meta(
    llm: LLMPort,
    prompt: str,
    *,
    system: str | None = None,
    schema: type[T] | None = None,
    retries: int = 1,
    temperature: float | None = None,
    logger_: logging.Logger | None = None,
    validate: Callable[[Any], str | None] | None = None,
    on_attempt: Callable[[dict[str, Any]], None] | None = None,
    **kwargs: Any,
) -> tuple[T | Any | None, list[dict[str, Any]]]:
    """记录每次尝试，跨字段校验也使用同一个重试预算。"""
    log = logger_ or logger
    system_prompt = _compose_system(system)
    current_prompt = prompt
    attempts: list[dict[str, Any]] = []

    def record(meta: dict[str, Any]) -> None:
        attempts.append(meta)
        if on_attempt is not None:
            on_attempt(meta)

    for attempt in range(retries + 1):
        try:
            result = llm.chat(
                current_prompt, system=system_prompt, temperature=temperature, **kwargs,
            )
        except Exception as exc:
            record({
                "attempt": attempt + 1, "status": "call_failed", "error": type(exc).__name__,
            })
            raise
        value = extract_json(result.content)
        error: str | None = None

        if value is None:
            error = "不是合法 JSON"
        elif schema is not None:
            try:
                value = schema.model_validate(value)
            except ValidationError as exc:
                error = f"JSON 字段不符合约定（{exc.error_count()} 处）"

        if error is None and validate is not None:
            error = validate(value)

        meta: dict[str, Any] = {
            "attempt": attempt + 1,
            "status": "accepted" if error is None else "invalid",
            "modelRequested": result.model or None,
            "modelResponse": result.response_model,
            "responseId": result.response_id,
        }
        if error is not None:
            meta["reason"] = error
        record(meta)
        if error is None:
            log.debug(
                "llm json ok",
                extra={**meta, "tokens": result.usage},
            )
            return value, attempts

        log.warning(
            "llm json parse failed, retrying",
            extra=meta,
        )
        current_prompt = (
            f"{prompt}\n\n【纠正】你上一次的输出{error}。"
            "请严格只输出一个合法 JSON 对象，不要任何解释。"
        )

    return None, attempts


def chat_json_required(
    llm: LLMPort,
    prompt: str,
    *,
    system: str | None = None,
    schema: type[T] | None = None,
    retries: int = 1,
    **kwargs: Any,
) -> T | Any:
    """同 `chat_json`，但最终失败时抛 `LLMUnavailableError`（由统一异常处理转 503）。"""
    value = chat_json(
        llm, prompt, system=system, schema=schema, retries=retries, **kwargs
    )
    if value is None:
        raise LLMUnavailableError("智能服务返回格式异常，请稍后重试")
    return value
