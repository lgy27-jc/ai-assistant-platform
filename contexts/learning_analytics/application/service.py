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
        courses, total, completed, last_completed = self.repository.catalog_stats(student_id)
        last_answered = self.repository.last_answered_at(student_id)
        last_activity = max(
            (t for t in (last_completed, last_answered) if t is not None), default=None
        )
        return build_report(
            summarize(self.repository.graded_answers(student_id)),
            course_count=courses,
            total_videos=total,
            completed_videos=completed,
            last_activity=last_activity,
            weak_threshold=self.weak_threshold,
            weak_limit=self.weak_limit,
            explain=self.explain,
        )
