"""Read-only student analytics endpoint."""

from functools import partial

from fastapi import APIRouter

from contexts.learning_analytics.application.service import AnalyticsService
from contexts.learning_analytics.infrastructure.attribution import explain_weak_point
from contexts.learning_analytics.infrastructure.repository import AnalyticsRepository
from shared.infrastructure.dependencies import LLM, AppSettings, DbSession
from shared.infrastructure.web import ApiResponse, ok

router = APIRouter()


@router.get("/student/{studentId}")
def student_analytics(
    studentId: str, db: DbSession, llm: LLM, settings: AppSettings
) -> ApiResponse:
    service = AnalyticsService(
        repository=AnalyticsRepository(db),
        settings=settings,
        explain=partial(explain_weak_point, llm),
    )
    return ok(service.student_report(studentId))
