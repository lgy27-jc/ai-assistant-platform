"""FastAPI 依赖装配（组合根）。

出题/批改的**具体实现**由 ``composition`` 注入，self_practice 只依赖端口。
批改生产者（exam_grading）由仕麒负责，未交付时这里转成明确的 503，
避免启动/出题接口被一个尚未实现的依赖拖垮。
"""

from __future__ import annotations

from fastapi import Depends

from composition.dependencies import question_adapter_dep
from composition.producers import build_grading_adapter
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.ports import GradingPort, QuestionGenerationPort
from contexts.self_practice.infrastructure.repository import PracticeRepository
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.dependencies import LLM, AppSettings, DbSession


def get_practice_service(
    db: DbSession,
    settings: AppSettings,
    question_gen: QuestionGenerationPort = Depends(question_adapter_dep),
) -> PracticeService:
    """出题/历史/详情等不需要批改能力的用例。"""
    return PracticeService(
        repository=PracticeRepository(db),
        question_gen=question_gen,
        settings=settings,
    )


def grading_port(llm: LLM, settings: AppSettings) -> GradingPort:
    """延迟到「提交判分」时才装配批改生产者。

    ``build_grading_adapter`` 在模块未交付时抛 RuntimeError；这里转换成
    50001，前端可提示「稍后重试 / 转人工」。
    """
    try:
        return build_grading_adapter(llm=llm, settings=settings)
    except RuntimeError as exc:
        raise LLMUnavailableError(
            "批改服务暂未就绪（exam_grading 尚未交付），请稍后重试"
        ) from exc


def get_grading_service(
    db: DbSession,
    settings: AppSettings,
    question_gen: QuestionGenerationPort = Depends(question_adapter_dep),
    grading: GradingPort = Depends(grading_port),
) -> PracticeService:
    """提交判分用例：注入批改端口。"""
    return PracticeService(
        repository=PracticeRepository(db),
        question_gen=question_gen,
        settings=settings,
        grading=grading,
    )
