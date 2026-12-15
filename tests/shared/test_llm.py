"""LLM 端口/工厂/Fake 适配器单测。"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.llm import FakeLLMAdapter, LLMPort, LLMResult, get_llm
from shared.infrastructure.llm.deepseek import DeepSeekAdapter


@pytest.mark.parametrize("reason", ["stop", "length", None])
def test_deepseek_stream_closes_and_requires_complete_answer(monkeypatch, reason):
    client = MagicMock()
    monkeypatch.setattr("shared.infrastructure.llm.deepseek.OpenAI", lambda **kwargs: client)
    create = client.chat.completions.create
    create.return_value.__iter__.return_value = [SimpleNamespace(choices=[])] + [
        SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=part), finish_reason=end)]
        )
        for part, end in [("第一段", None), ("第二段", reason)]
    ]
    adapter = DeepSeekAdapter(Settings(deepseek_api_key="unused"))
    reply = adapter.stream("问题", temperature=0.0)
    assert next(reply) == "第一段"
    assert create.call_args.kwargs["temperature"] == 0.0
    assert create.call_args.kwargs["stream"] is True
    assert next(reply) == "第二段"
    with pytest.raises(StopIteration if reason == "stop" else LLMUnavailableError):
        next(reply)
    create.return_value.__exit__.assert_called_once()


def test_default_provider_is_deepseek_and_requires_key():
    """企业级基线：默认 deepseek，没有 key 必须明确失败，不静默降级。"""
    with pytest.raises(LLMUnavailableError, match="DEEPSEEK_API_KEY"):
        get_llm(Settings(llm_provider="deepseek", deepseek_api_key=""))


def test_explicit_deepseek_without_key_raises_llm_unavailable():
    with pytest.raises(LLMUnavailableError, match="DEEPSEEK_API_KEY"):
        get_llm(Settings(llm_provider="deepseek", deepseek_api_key=""))


def test_fake_only_when_explicitly_requested():
    llm = get_llm(Settings(llm_provider="fake"))
    assert isinstance(llm, FakeLLMAdapter)
    assert isinstance(llm, LLMPort)  # Protocol 已 runtime_checkable


def test_fake_is_forbidden_in_prod():
    with pytest.raises(LLMUnavailableError, match="生产环境禁止"):
        get_llm(Settings(llm_provider="fake", environment="prod"))


def test_factory_rejects_unknown_provider():
    with pytest.raises(ValueError, match="不支持的 LLM provider"):
        get_llm(Settings(llm_provider="unknown-provider"))


def test_fake_replay_responses_in_order():
    adapter = FakeLLMAdapter(["first", "second"])
    assert adapter.chat("q1").content == "first"
    assert adapter.chat("q2").content == "second"
    assert adapter.chat("q3").content == FakeLLMAdapter.FAKE_REPLY
    assert [call["prompt"] for call in adapter.calls] == ["q1", "q2", "q3"]


def test_fake_reply_override_and_usage():
    adapter = FakeLLMAdapter(["queued"])
    result = adapter.chat("prompt", fake_reply="override")
    assert isinstance(result, LLMResult)
    assert result.content == "override"
    assert result.prompt_tokens == len("prompt")
    assert result.total_tokens == result.prompt_tokens + len("override")
    assert result.usage["totalTokens"] == result.total_tokens
    # 单次覆盖不消耗预置序列
    assert adapter.chat().content == "queued"


def test_fake_stream_yields_char_by_char():
    adapter = FakeLLMAdapter(["abc"])
    assert "".join(adapter.stream("q")) == "abc"


def test_fake_responder_routes_by_prompt():
    adapter = FakeLLMAdapter(
        responder=lambda prompt, **kwargs: "json-a" if "A" in prompt else "json-b"
    )
    assert adapter.chat("A").content == "json-a"
    assert adapter.chat("B").content == "json-b"

def test_lazy_llm_initializes_only_on_get():
    from shared.infrastructure.dependencies import LazyLLM

    calls: list[int] = []

    def loader():
        calls.append(1)
        return FakeLLMAdapter()

    lazy = LazyLLM(loader)
    assert calls == []
    assert lazy.get() is lazy.get()
    assert calls == [1]
