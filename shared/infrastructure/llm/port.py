"""LLM 端口与结果类型。

所有上下文只依赖本文件定义的 `LLMPort` 协议；测试注入 `FakeLLMAdapter`，
生产由 `factory.get_llm` 按配置分派到 DeepSeek 适配器。

提示：需要「让模型稳定返回 JSON」时，不要各自写解析/重试，统一用
`shared.infrastructure.llm.json_chat.chat_json`。
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass
class LLMResult:
    """一次 LLM 调用的结果与 token 用量。"""

    content: str = ""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    model: str = ""
    raw: Any = field(default=None, repr=False)
    response_model: str | None = None
    response_id: str | None = None

    @property
    def usage(self) -> dict[str, int]:
        return {
            "promptTokens": self.prompt_tokens,
            "completionTokens": self.completion_tokens,
            "totalTokens": self.total_tokens,
        }


@runtime_checkable
class LLMPort(Protocol):
    """LLM 调用抽象（同步 chat + 流式 stream）。

    实现者（DeepSeekAdapter / FakeLLMAdapter）必须接受同样的关键字参数，
    未知参数通过 `**kwargs` 透传，避免换模型时改调用方。
    """

    def chat(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float | None = None,
        **kwargs: Any,
    ) -> LLMResult: ...

    def stream(
        self,
        prompt: str,
        *,
        system: str | None = None,
        **kwargs: Any,
    ) -> Iterator[str]: ...
