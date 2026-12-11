"""生产者的 FastAPI 依赖：出题使用 llm_dep，批改使用 lazy_llm_dep。

self_practice/interface/dependencies.py 直接使用：

    from composition.dependencies import grading_adapter_dep, question_adapter_dep

生产者未交付/初始化失败时统一转成 503（LLMUnavailableError），
避免在 context 里重复写装配与异常转换。
"""

from collections.abc import Iterator
from typing import Any

from fastapi import Depends

from composition.producers import build_grading_adapter, build_question_adapter
from contracts.practice import GradingPort, QuestionGenerationPort
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.dependencies import LazyLLM, LazyLLMDep, llm_dep, settings_dep
from shared.infrastructure.llm.port import LLMPort, LLMResult


def _load_adapter(factory, *, llm: LLMPort, settings: Settings, message: str):
    try:
        return factory(llm=llm, settings=settings)
    except RuntimeError as exc:
        raise LLMUnavailableError(message) from exc


def question_adapter_dep(
    llm: LLMPort = Depends(llm_dep),
    settings: Settings = Depends(settings_dep),
) -> QuestionGenerationPort:
    return _load_adapter(
        build_question_adapter,
        llm=llm,
        settings=settings,
        message="出题服务暂未就绪（exam_paper_generation 尚未交付），请稍后重试",
    )


class _DeferredLLM:
    """保持生产者的 LLMPort 接口，客观判分和交卷校验无需初始化模型。"""

    def __init__(self, model: LazyLLM) -> None:
        self._model = model

    def chat(self, prompt: str, **kwargs: Any) -> LLMResult:
        return self._model.get().chat(prompt, **kwargs)

    def stream(self, prompt: str, **kwargs: Any) -> Iterator[str]:
        return self._model.get().stream(prompt, **kwargs)


def grading_adapter_dep(
    model: LazyLLMDep,
    settings: Settings = Depends(settings_dep),
) -> GradingPort:
    return _load_adapter(
        build_grading_adapter,
        llm=_DeferredLLM(model),
        settings=settings,
        message="批改服务暂未就绪（exam_grading 尚未交付），请稍后重试",
    )


__all__ = ["question_adapter_dep", "grading_adapter_dep"]
