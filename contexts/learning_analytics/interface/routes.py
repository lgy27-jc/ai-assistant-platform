"""Read-only student analytics endpoint.

身份语义（docs/api-contract.md §3）：与练习接口共用同一套 token 校验，
匿名 → 401/40100，路径 ``studentId`` 与 token 身份不一致 → 403/40300，
一致 → 200。``studentId`` 最终以 token 为准，客户端自报值只做一致性校验。

依赖直接从 ``shared.infrastructure.auth.dependencies`` 取（不复制、不包装）：
``dependency_overrides[get_identity]`` 的 key 必须与各领域 ``Depends`` 的对象是
同一个函数，包装一层会让测试替身静默失效（见 tests/shared/test_auth_dependencies.py）。
"""

from fastapi import APIRouter, Depends

from contexts.learning_analytics.application.service import AnalyticsService
from contexts.learning_analytics.interface.dependencies import get_analytics_service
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
    return ok(service.get_student_report(resolve_student_id(identity, studentId)))
