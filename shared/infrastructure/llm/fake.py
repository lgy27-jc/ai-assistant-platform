"""Fake LLM 适配器：本地开发与测试用，不发起任何外部请求。

两种用法：

1. 顺序回放：`FakeLLMAdapter(["第一条", "第二条"])`
2. 按 prompt 路由（推荐给并行出题/多轮对话测试）：

   ```python
   llm = FakeLLMAdapter(responder=lambda prompt, **kw: '{"ok": true}')
   ```
"""

from collections.abc import Callable, Iterator, Sequence
from typing import Any

from shared.infrastructure.llm.port import LLMResult


class FakeLLMResult(LLMResult):
    """兼容早期骨架命名的结果类型，行为与 `LLMResult` 一致。"""

    def __init__(self, content: str, **kwargs: Any) -> None:
        super().__init__(content=content, **kwargs)


class FakeLLMAdapter:
    """可预设回复序列 / 自定义 responder 的假 LLM。"""

    FAKE_REPLY = "这是 FakeLLMAdapter 的固定测试回复。"

    def __init__(
        self,
        responses: Sequence[str] | None = None,
        *,
        default_reply: str | None = None,
        responder: Callable[..., str] | None = None,
    ) -> None:
        self._responses: list[str] = list(responses) if responses else []
        self.default_reply = default_reply or self.FAKE_REPLY
        self.responder = responder
        self.calls: list[dict[str, Any]] = []

    def set_responses(self, responses: Sequence[str]) -> None:
        """重置待回放的回复序列。"""
        self._responses = list(responses)

    def _next_content(self, prompt: str, kwargs: dict[str, Any]) -> str:
        if "fake_reply" in kwargs:
            return str(kwargs.pop("fake_reply"))
        if self.responder is not None:
            return str(self.responder(prompt, **kwargs))
        if self._responses:
            return self._responses.pop(0)
        return self.default_reply

    def chat(
        self,
        prompt: str = "",
        *,
        system: str | None = None,
        temperature: float | None = None,
        **kwargs: Any,
    ) -> LLMResult:
        record = {"prompt": prompt, "system": system, "temperature": temperature, **kwargs}
        self.calls.append(record)
        content = self._next_content(prompt, dict(kwargs))
        prompt_tokens = len(prompt)
        completion_tokens = len(content)
        return LLMResult(
            content=content,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            model="fake",
        )

    def stream(
        self,
        prompt: str = "",
        *,
        system: str | None = None,
        **kwargs: Any,
    ) -> Iterator[str]:
        self.calls.append({"prompt": prompt, "system": system, **kwargs})
        yield from self._next_content(prompt, dict(kwargs))
