"""FastAPI 依赖装配（组合根）。

出题/批改的具体实现由 composition 注入，self_practice 只依赖端口。
批改端点不再依赖出题端口，避免一个生产者缺失拖垮另一个用例。
"""

from __future__ import annotations

from fastapi import Depends

from composition.dependencies import grading_adapter_dep, question_adapter_dep
from contexts.self_practice.application.service import PracticeService
from contexts.self_practice.domain.ports import GradingPort, QuestionGenerationPort
from contexts.self_practice.infrastructure.repository import PracticeRepository
from shared.infrastructure.dependencies import AppSettings, DbSession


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


def get_grading_service(
    db: DbSession,
    settings: AppSettings,
    grading: GradingPort = Depends(grading_adapter_dep),
) -> PracticeService:
    """提交判分用例：只注入批改端口，不依赖出题适配器。"""
    return PracticeService(
        repository=PracticeRepository(db),
        settings=settings,
        grading=grading,
    )
