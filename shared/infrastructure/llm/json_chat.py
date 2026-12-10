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
    log = logger_ or logger
    system_prompt = _compose_system(system)
    current_prompt = prompt

    for attempt in range(retries + 1):
        result = llm.chat(
            current_prompt,
            system=system_prompt,
            temperature=temperature,
            **kwargs,
        )
        value = extract_json(result.content)
        error: str | None = None

        if value is None:
            error = "不是合法 JSON"
        elif schema is not None:
            try:
                value = schema.model_validate(value)
            except ValidationError as exc:
                error = f"JSON 字段不符合约定（{exc.error_count()} 处）"

        if error is None:
            log.debug(
                "llm json ok",
                extra={"attempt": attempt + 1, "tokens": result.usage},
            )
            return value

        log.warning(
            "llm json parse failed, retrying",
            extra={"attempt": attempt + 1, "reason": error},
        )
        current_prompt = (
            f"{prompt}\n\n【纠正】你上一次的输出{error}。"
            "请严格只输出一个合法 JSON 对象，不要任何解释。"
        )

    return None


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
