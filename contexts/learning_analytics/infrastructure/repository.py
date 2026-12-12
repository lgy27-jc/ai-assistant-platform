"""Read the existing practice and catalog tables with no writes."""

from collections.abc import Iterator
from datetime import datetime

from sqlalchemy import and_, distinct, func, select
from sqlalchemy.orm import Session

from contexts.learning_analytics.domain.repository import AnalyticsRepositoryPort
from contexts.learning_analytics.domain.statistics import AnswerFact
from shared.common.util.time_util import to_date_str
from shared.infrastructure.db.models import (
    Chapter,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentCourse,
    Video,
)


class AnalyticsRepository(AnalyticsRepositoryPort):
    def __init__(self, db: Session) -> None:
        self._db = db

    def catalog_stats(self, student_id: str) -> tuple[int, int]:
        purchased = (
            select(StudentCourse.courseId.label("course_id"))
            .where(StudentCourse.studentId == student_id)
            .distinct()
            .subquery()
        )
        course_count = self._db.scalar(select(func.count()).select_from(purchased)) or 0
        total_videos = self._db.scalar(
            select(func.count(distinct(Video.videoId)))
            .select_from(Video)
            .outerjoin(Chapter, Video.chapterId == Chapter.chapterId)
            .join(
                purchased, func.coalesce(Video.courseId, Chapter.courseId) == purchased.c.course_id
            )
        )
        return course_count, total_videos or 0

    def last_activity_at(self, student_id: str) -> datetime | None:
        # 作答归属放在连接条件中，保留本人已交卷但没有作答行的会话。
        submitted, answered = self._db.execute(
            select(func.max(PracticeSession.submittedAt), func.max(PracticeAnswer.answeredAt))
            .select_from(PracticeSession)
            .outerjoin(
                PracticeAnswer,
                and_(
                    PracticeAnswer.practiceId == PracticeSession.practiceId,
                    PracticeAnswer.studentId == PracticeSession.studentId,
                ),
            )
            .where(PracticeSession.studentId == student_id, PracticeSession.status == "submitted")
        ).one()
        return max((t for t in (submitted, answered) if t is not None), default=None)

    def graded_answers(self, student_id: str) -> Iterator[AnswerFact]:
        chapter_id = func.coalesce(Video.chapterId, PracticeSession.chapterId)
        activity = func.coalesce(PracticeSession.submittedAt, PracticeAnswer.answeredAt)
        statement = (
            select(
                chapter_id.label("chapter_id"),
                Chapter.title.label("chapter_title"),
                activity.label("activity"),
                PracticeQuestion.questionType,
                PracticeAnswer.score,
                PracticeAnswer.maxScore,
                PracticeAnswer.isCorrect,
                PracticeAnswer.feedback,
            )
            .select_from(PracticeAnswer)
            .join(PracticeSession, PracticeAnswer.practiceId == PracticeSession.practiceId)
            .join(
                PracticeQuestion,
                and_(
                    PracticeAnswer.questionId == PracticeQuestion.questionId,
                    PracticeAnswer.practiceId == PracticeQuestion.practiceId,
                ),
            )
            .outerjoin(Video, PracticeQuestion.videoId == Video.videoId)
            .outerjoin(Chapter, chapter_id == Chapter.chapterId)
            .where(
                *_submitted_by(student_id),
                PracticeAnswer.score.is_not(None),
                PracticeAnswer.gradingStatus == "auto",
            )
            .order_by(activity.desc(), PracticeAnswer.answeredAt.desc(), PracticeAnswer.answerId)
            .execution_options(yield_per=256)
        )
        with self._db.execute(statement) as rows:
            for row in rows:
                yield AnswerFact(
                    chapter_id=row.chapter_id,
                    chapter_title=row.chapter_title,
                    period_date=to_date_str(row.activity),
                    question_type=row.questionType,
                    score=row.score,
                    max_score=row.maxScore,
                    correct=row.isCorrect,
                    feedback=row.feedback,
                )


def _submitted_by(student_id: str):
    return (
        PracticeSession.studentId == student_id,
        PracticeAnswer.studentId == student_id,
        PracticeSession.status == "submitted",
    )
