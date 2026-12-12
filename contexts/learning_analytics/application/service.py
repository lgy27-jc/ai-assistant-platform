"""Orchestrate analytics without HTTP, database or model dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from contexts.learning_analytics.application.report import build_report
from contexts.learning_analytics.domain.repository import AnalyticsRepositoryPort
from contexts.learning_analytics.domain.statistics import summarize


@dataclass(frozen=True)
class AnalyticsService:
    repository: AnalyticsRepositoryPort
    explain: Callable[[str, float, list[str]], str]
    weak_threshold: float
    weak_limit: int

    def get_student_report(self, student_id: str) -> dict[str, Any]:
        courses, total = self.repository.catalog_stats(student_id)
        return build_report(
            summarize(self.repository.graded_answers(student_id)),
            course_count=courses,
            total_videos=total,
            last_activity=self.repository.last_activity_at(student_id),
            weak_threshold=self.weak_threshold,
            weak_limit=self.weak_limit,
            explain=self.explain,
        )
