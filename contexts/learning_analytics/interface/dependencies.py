"""Composition root for the read-only analytics endpoint."""

from functools import cache, partial

from contexts.learning_analytics.application.service import AnalyticsService
from contexts.learning_analytics.infrastructure.attribution import explain_weak_point
from contexts.learning_analytics.infrastructure.repository import AnalyticsRepository
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.dependencies import AppSettings, DbSession, LazyLLMDep
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability import get_logger

logger = get_logger(__name__)


def get_analytics_service(
    db: DbSession, settings: AppSettings, model: LazyLLMDep
) -> AnalyticsService:
    @cache
    def optional_model() -> LLMPort | None:
        # Cache missing configuration only for this report, not across requests.
        try:
            return model.get()
        except LLMUnavailableError as exc:
            logger.warning("学情归因模型不可用", exception=type(exc).__name__)
            return None

    return AnalyticsService(
        repository=AnalyticsRepository(db),
        explain=partial(explain_weak_point, optional_model),
        weak_threshold=settings.weak_point_threshold,
        weak_limit=settings.weak_point_max,
    )
