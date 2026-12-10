"""LLM 适配器工厂。

企业级基线：**默认 deepseek**，必须配置 `DEEPSEEK_API_KEY`；不做自动降级。
`fake` 只在自动化测试里显式指定（`LLM_PROVIDER=fake` 或直接构造 FakeLLMAdapter）。

无 key / 依赖缺失时统一转成 `LLMUnavailableError`（HTTP 503），
而不是裸 RuntimeError（会被当成 500 内部错误）。
"""

import logging

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.llm.fake import FakeLLMAdapter
from shared.infrastructure.llm.port import LLMPort

logger = logging.getLogger(__name__)

def get_llm(settings: Settings | None = None) -> LLMPort:
    """按 `llm_provider` 返回适配器：deepseek（默认）/ fake（仅测试）。"""
    settings = settings or get_settings()
    provider = (settings.llm_provider or "").strip().lower()

    if provider == "fake":
        if settings.environment.strip().lower() == "prod":
            raise LLMUnavailableError("生产环境禁止 LLM_PROVIDER=fake，请配置 deepseek")
        logger.warning("LLM_PROVIDER=fake：仅允许用于自动化测试")
        return FakeLLMAdapter()

    if provider != "deepseek":
        raise ValueError(
            f"不支持的 LLM provider: {settings.llm_provider!r}（可选 deepseek / fake）"
        )

    if not settings.deepseek_api_key:
        raise LLMUnavailableError(
            "DEEPSEEK_API_KEY 未配置：请在 .env 或系统环境变量中配置后重启服务"
        )

    from shared.infrastructure.llm.deepseek import DeepSeekAdapter

    try:
        return DeepSeekAdapter(settings)
    except RuntimeError as exc:
        raise LLMUnavailableError(f"无法初始化 DeepSeek 适配器：{exc}") from exc
