"""Read-only student analytics endpoint."""

from fastapi import APIRouter, Depends

from contexts.learning_analytics.application.service import AnalyticsService
from contexts.learning_analytics.interface.dependencies import get_analytics_service
from shared.infrastructure.web import ApiResponse, ok

router = APIRouter()


@router.get("/student/{studentId}")
def student_analytics(
    studentId: str, service: AnalyticsService = Depends(get_analytics_service)
) -> ApiResponse:
    return ok(service.get_student_report(studentId))
