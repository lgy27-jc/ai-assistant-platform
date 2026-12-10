"""生产者的 FastAPI 依赖：测试可统一 override `llm_dep` 注入 FakeLLM。

`self_practice/interface/dependencies.py` 直接使用：

    from composition.dependencies import grading_adapter_dep, question_adapter_dep

    def get_service(
        db: DbSession,
        llm: LLM,
        question_gen: QuestionGenerationPort = Depends(question_adapter_dep),
        grading: GradingPort = Depends(grading_adapter_dep),
    ) -> PracticeService:
        ...
"""

from fastapi import Depends

from composition.producers import build_grading_adapter, build_question_adapter
from contexts.self_practice.domain.ports import GradingPort, QuestionGenerationPort
from shared.infrastructure.config import Settings
from shared.infrastructure.dependencies import llm_dep, settings_dep
from shared.infrastructure.llm.port import LLMPort


def question_adapter_dep(
    llm: LLMPort = Depends(llm_dep),
    settings: Settings = Depends(settings_dep),
) -> QuestionGenerationPort:
    return build_question_adapter(llm=llm, settings=settings)


def grading_adapter_dep(
    llm: LLMPort = Depends(llm_dep),
    settings: Settings = Depends(settings_dep),
) -> GradingPort:
    return build_grading_adapter(llm=llm, settings=settings)


__all__ = ["question_adapter_dep", "grading_adapter_dep"]
