"""Read-only student analytics endpoint."""

from fastapi import APIRouter, Depends

from contexts.learning_analytics.application.service import AnalyticsService
from contexts.learning_analytics.interface.dependencies import get_analytics_service
from shared.common.exception import ForbiddenError
from shared.infrastructure.auth.dependencies import get_identity, resolve_student_id
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from shared.infrastructure.web import ApiResponse, ok

router = APIRouter()


@router.get("/student/{studentId}")
def student_analytics(
    studentId: str,
    identity: MbzIdentity = Depends(get_identity),
    service: AnalyticsService = Depends(get_analytics_service),
) -> ApiResponse:
    if not studentId.strip():
        raise ForbiddenError("学员 ID 与登录身份不一致")
    owner_id = resolve_student_id(identity, studentId)
    return ok(service.get_student_report(owner_id))
