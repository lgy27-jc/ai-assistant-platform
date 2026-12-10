"""Build the frozen analytics response from the learning facts."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from contexts.learning_analytics.domain.statistics import LearningStats
from shared.common.util.time_util import to_api_time


def build_report(
    stats: LearningStats,
    *,
    course_count: int,
    total_videos: int,
    completed_videos: int,
    last_activity: datetime | None,
    weak_threshold: float,
    weak_limit: int,
    explain: Callable[[str, float, list[str]], str],
) -> dict[str, Any]:
    return {
        "profile": {
            "courseCount": course_count,
            "completedVideoCount": completed_videos,
            "totalVideoCount": total_videos,
            "overallAccuracy": stats.overall_accuracy,
            "subjectiveAverageScore": stats.subjective_average,
            "lastActiveAt": to_api_time(last_activity),
        },
        "masteryTrend": [
            {
                "chapterId": chapter_id,
                "chapterTitle": stats.chapters[chapter_id].title,
                "periodDate": day,
                "accuracy": counts.accuracy,
            }
            for (day, chapter_id), counts in sorted(stats.trend.items())
        ],
        "weakPoints": [
            {
                "chapterId": chapter_id,
                "chapterTitle": chapter.title,
                "accuracy": chapter.counts.accuracy,
                "reason": explain(chapter.title, chapter.counts.accuracy, chapter.recent_feedback),
            }
            for chapter_id, chapter in stats.weak_chapters(weak_threshold, weak_limit)
        ],
    }
