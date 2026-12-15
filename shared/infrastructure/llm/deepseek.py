"""DeepSeek 适配器（官方 OpenAI 兼容接口）。

直接使用 `openai` SDK，不依赖 langchain，避免 `langchain-core` 版本冲突；
API 地址与密钥来自 `DEEPSEEK_API_BASE` / `DEEPSEEK_API_KEY`。
"""

from collections.abc import Iterator
from typing import Any

from openai import OpenAI

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.llm.port import LLMResult


def _messages(prompt: str, system: str | None) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    return messages


class DeepSeekAdapter:
    """生产环境 LLM 适配器，实现 `LLMPort`。"""

    def __init__(self, settings: Settings) -> None:
        if not settings.deepseek_api_key:
            raise RuntimeError(
                "DEEPSEEK_API_KEY 未配置：请在 .env 或环境变量中设置 DEEPSEEK_API_KEY 与 DEEPSEEK_API_BASE"
            )
        self._model_name = settings.llm_model
        self._default_temperature = settings.llm_temperature
        self._client = OpenAI(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_api_base,
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
        )

    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        **kwargs: Any,
    ) -> LLMResult:
        response = self._client.chat.completions.create(
            model=self._model_name,
            messages=_messages(prompt, system),
            temperature=(
                self._default_temperature if temperature is None else temperature
            ),
            **kwargs,
        )
        content = response.choices[0].message.content if response.choices else ""
        usage = response.usage
        prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
        completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
        return LLMResult(
            content=content or "",
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=int(getattr(usage, "total_tokens", prompt_tokens + completion_tokens) or 0),
            model=self._model_name,
            raw=response,
            response_model=getattr(response, "model", None),
            response_id=getattr(response, "id", None),
        )

    def stream(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        stream = self._client.chat.completions.create(
            model=self._model_name,
            messages=_messages(prompt, system),
            temperature=self._default_temperature if temperature is None else temperature,
            stream=True,
            **kwargs,
        )
        finished = False
        with stream:
            for chunk in stream:
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                if choice.delta.content:
                    yield choice.delta.content
                if choice.finish_reason == "stop":
                    finished = True
        # 连接提前关闭或触及生成上限时，不能把半截回复写成成功的历史消息。
        if not finished:
            raise LLMUnavailableError()
