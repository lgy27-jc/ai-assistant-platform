"""LLM 端口、适配器、工厂与 JSON 辅助。"""

from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.fake import FakeLLMAdapter, FakeLLMResult
from shared.infrastructure.llm.json_chat import chat_json, chat_json_required
from shared.infrastructure.llm.port import LLMPort, LLMResult

__all__ = [
    "LLMPort",
    "LLMResult",
    "FakeLLMAdapter",
    "FakeLLMResult",
    "get_llm",
    "chat_json",
    "chat_json_required",
]
