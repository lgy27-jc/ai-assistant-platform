"""LLM JSON 辅助：解析 + schema 校验 + 重试一次。"""

import pytest
from pydantic import BaseModel

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.llm import FakeLLMAdapter
from shared.infrastructure.llm.json_chat import chat_json, chat_json_required


class Intent(BaseModel):
    intent: str


def test_parses_json_from_markdown_block():
    llm = FakeLLMAdapter(['\n```json\n{"intent": "faq"}\n```\n'])
    result = chat_json(llm, "分类", schema=Intent)
    assert isinstance(result, Intent)
    assert result.intent == "faq"


def test_retries_once_then_succeeds():
    llm = FakeLLMAdapter(["不是 JSON", '{"intent": "faq"}'])
    result = chat_json(llm, "分类", schema=Intent)
    assert result.intent == "faq"
    assert len(llm.calls) == 2


def test_returns_none_after_retry_exhausted():
    llm = FakeLLMAdapter(["不是 JSON", "还不是 JSON"])
    assert chat_json(llm, "分类", schema=Intent) is None
    assert len(llm.calls) == 2


def test_schema_validation_failure_triggers_retry():
    llm = FakeLLMAdapter(['{"unexpected": 1}', '{"intent": "ok"}'])
    result = chat_json(llm, "分类", schema=Intent)
    assert result.intent == "ok"
    assert len(llm.calls) == 2


def test_required_raises_llm_unavailable():
    llm = FakeLLMAdapter(["bad", "bad"])
    with pytest.raises(LLMUnavailableError):
        chat_json_required(llm, "分类", schema=Intent)
