"""Fake LLM 适配器（用于本地开发与测试）。"""

from typing import Any

from shared.infrastructure.llm.port import LLMResult


class FakeLLMResult(LLMResult):
    """假 LLM 返回结果：content 为固定假话。"""

    content: str

    def __init__(self, content: str) -> None:
        self.content = content


class FakeLLMAdapter:
    """固定回复的假 LLM；测试注入它即可，不发外部请求。"""

    FAKE_REPLY = "这是 FakeLLMAdapter 的固定测试回复。"

    def chat(self, prompt: str = "", **kwargs: Any) -> FakeLLMResult:
        """直接返回固定假话。"""
        return FakeLLMResult(self.FAKE_REPLY)
