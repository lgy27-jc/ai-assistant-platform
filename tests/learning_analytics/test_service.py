from datetime import datetime

import pytest

from contexts.learning_analytics.application.service import AnalyticsService
from contexts.learning_analytics.domain.statistics import AnswerFact


class ReportFacts:
    def catalog_stats(self, student_id):
        return 1, 4, 2, datetime(2026, 12, 11, 1)

    def last_answered_at(self, student_id):
        return datetime(2026, 12, 10, 23)

    def graded_answers(self, student_id):
        for chapter, correct in [
            ("b", False),
            ("a", False),
            ("c", False),
            ("c", False),
            (None, True),
        ]:
            yield AnswerFact(
                chapter, None, "2026-12-10", "code", 10 if correct else 0, 10, correct, " "
            )


def test_report_preserves_global_only_answers_and_ranks_ties_before_explaining():
    calls = []

    def explain(title, accuracy, feedback):
        calls.append((title, feedback))
        return "建议练习"

    report = AnalyticsService(
        ReportFacts(), explain, weak_threshold=0.6, weak_limit=2
    ).get_student_report("s")
    assert report["profile"]["lastActiveAt"] == "2026-12-11T09:00:00+08:00"
    assert report["profile"]["overallAccuracy"] == pytest.approx(1 / 5)
    assert [item["chapterId"] for item in report["masteryTrend"]] == ["a", "b", "c"]
    assert [item["chapterId"] for item in report["weakPoints"]] == ["c", "a"]
    assert calls == [("c", []), ("a", [])]
