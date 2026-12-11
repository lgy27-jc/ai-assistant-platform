"""Read-only student analytics endpoint."""

from functools import partial

from fastapi import APIRouter

from contexts.learning_analytics.application.report import build_report
from contexts.learning_analytics.domain.statistics import summarize
from contexts.learning_analytics.infrastructure.attribution import explain_weak_point
from contexts.learning_analytics.infrastructure.repository import AnalyticsRepository
from shared.infrastructure.dependencies import LLM, AppSettings, DbSession
from shared.infrastructure.web import ApiResponse, ok

router = APIRouter()


@router.get("/student/{studentId}")
def student_analytics(
    studentId: str, db: DbSession, llm: LLM, settings: AppSettings
) -> ApiResponse:
    repository = AnalyticsRepository(db)
    course_count, total, completed, last_completed = repository.catalog_stats(studentId)
    last_answered = repository.last_answered_at(studentId)
    last_activity = max(
        (timestamp for timestamp in (last_completed, last_answered) if timestamp is not None),
        default=None,
    )
    return ok(
        build_report(
            summarize(repository.graded_answers(studentId)),
            course_count=course_count,
            total_videos=total,
            completed_videos=completed,
            last_activity=last_activity,
            weak_threshold=settings.weak_point_threshold,
            weak_limit=settings.weak_point_max,
            explain=partial(explain_weak_point, llm),
        )
    )
