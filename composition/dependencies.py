"""生产者的 FastAPI 依赖：测试可统一 override llm_dep 注入 FakeLLM。

self_practice/interface/dependencies.py 直接使用：

    from composition.dependencies import grading_adapter_dep, question_adapter_dep

生产者未交付/初始化失败时统一转成 503（LLMUnavailableError），
避免在 context 里重复写装配与异常转换。
"""

from fastapi import Depends

from composition.producers import build_grading_adapter, build_question_adapter
from contexts.self_practice.domain.ports import GradingPort, QuestionGenerationPort
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.config import Settings
from shared.infrastructure.dependencies import llm_dep, settings_dep
from shared.infrastructure.llm.port import LLMPort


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


def grading_adapter_dep(
    llm: LLMPort = Depends(llm_dep),
    settings: Settings = Depends(settings_dep),
) -> GradingPort:
    return _load_adapter(
        build_grading_adapter,
        llm=llm,
        settings=settings,
        message="批改服务暂未就绪（exam_grading 尚未交付），请稍后重试",
    )


__all__ = ["question_adapter_dep", "grading_adapter_dep"]
