"""健康检查：GET /health 与 GET /api/v1/health。"""

from fastapi import APIRouter

from shared.infrastructure.config import get_settings
from shared.infrastructure.db.session import check_database
from shared.infrastructure.web.response import ok

router = APIRouter()


@router.get("/health", summary="健康检查")
def health() -> dict:
    settings = get_settings()
    provider = (settings.llm_provider or "").strip().lower()
    if provider == "deepseek":
        llm_configured = bool(settings.deepseek_api_key)
    elif provider == "fake":
        llm_configured = True
    else:
        llm_configured = False
    return ok(
        {
            "status": "healthy",
            "environment": settings.environment,
            "version": settings.app_version,
            "database": "ok" if check_database() else "unavailable",
            "llmProvider": provider,
            "llmConfigured": llm_configured,
        }
    ).model_dump()
