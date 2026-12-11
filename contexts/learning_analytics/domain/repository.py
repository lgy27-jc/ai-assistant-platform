"""学情读模型仓储端口（application 只依赖本协议）。"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Protocol

from contexts.learning_analytics.domain.statistics import AnswerFact


class AnalyticsRepositoryPort(Protocol):
    def catalog_stats(
        self, student_id: str
    ) -> tuple[int, int, int, datetime | None]: ...

    def last_answered_at(self, student_id: str) -> datetime | None: ...

    def graded_answers(self, student_id: str) -> Iterable[AnswerFact]: ...
