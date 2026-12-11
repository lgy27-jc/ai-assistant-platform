"""学情看板用例编排：取数 -> 汇总 -> 组装冻结响应。

路由只负责参数校验与 ok()；SQL/LLM 细节分别由 infrastructure 的仓储与
explainer 承担，application 只依赖 domain 的仓储端口与可注入 explainer。
"""

from __future__ import annotations

from collections.abc import Callable

from contexts.learning_analytics.application.report import build_report
from contexts.learning_analytics.domain.repository import AnalyticsRepositoryPort
from contexts.learning_analytics.domain.statistics import summarize
from shared.infrastructure.config import Settings

ExplainWeakPoint = Callable[[str, float, list[str]], str]


class AnalyticsService:
    def __init__(
        self,
        *,
        repository: AnalyticsRepositoryPort,
        settings: Settings,
        explain: ExplainWeakPoint,
    ) -> None:
        self._repository = repository
        self._settings = settings
        self._explain = explain

    def student_report(self, student_id: str) -> dict:
        course_count, total, completed, last_completed = self._repository.catalog_stats(
            student_id
        )
        last_answered = self._repository.last_answered_at(student_id)
        last_activity = max(
            (
                timestamp
                for timestamp in (last_completed, last_answered)
                if timestamp is not None
            ),
            default=None,
        )
        return build_report(
            summarize(self._repository.graded_answers(student_id)),
            course_count=course_count,
            total_videos=total,
            completed_videos=completed,
            last_activity=last_activity,
            weak_threshold=self._settings.weak_point_threshold,
            weak_limit=self._settings.weak_point_max,
            explain=self._explain,
        )
