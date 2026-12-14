"""练习/章节考试的 SQLAlchemy 仓储（实现 domain 的 PracticeRepositoryPort）。

只负责持久化与查询，不承载业务规则；事务由本层方法自行提交/回滚，
application 不再 import SQLAlchemy 或 ORM 实体。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime, timedelta

from sqlalchemy import and_, distinct, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from contexts.self_practice.domain.repository import (
    AnswerDraft,
    AnswerState,
    CourseView,
    DuplicatePracticeSubmission,
    PracticeRepositoryPort,
    PracticeSessionState,
    SessionDraft,
    SessionTotals,
    VideoView,
)
from contexts.self_practice.infrastructure.mappers import question_content, row_to_question
from contracts.practice import Question
from shared.common.exception import NotFoundError
from shared.common.util.date_util import china_today_start_utc
from shared.common.util.id_util import new_id
from shared.infrastructure.db.models.business import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.db.models.sync_cache import (
    Chapter,
    Course,
    StudentCourse,
    Video,
)


class PracticeRepository(PracticeRepositoryPort):
    """练习会话、题目、作答与视频元数据的仓储。"""

    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------- 配额/会话
    def count_today_sessions(self, student_id: str, session_type: str) -> int:
        """按中国时区自然日统计该生某类出题次数（FR-040）。"""
        stmt = (
            select(func.count())
            .select_from(PracticeSession)
            .where(
                PracticeSession.studentId == student_id,
                PracticeSession.sessionType == session_type,
                PracticeSession.startedAt >= china_today_start_utc(),
            )
        )
        return int(self.session.scalar(stmt) or 0)

    def get_session(self, practice_id: str) -> PracticeSessionState | None:
        row = self.session.get(PracticeSession, practice_id, populate_existing=True)
        return None if row is None else _session_state(row)

    def list_unfinished(
        self, student_id: str, session_type: str
    ) -> Sequence[PracticeSessionState]:
        # 未交卷时会话还没有批改汇总，直接统计题目快照，不读取答案。
        count = (
            select(func.count(PracticeQuestion.questionId))
            .where(PracticeQuestion.practiceId == PracticeSession.practiceId)
            .scalar_subquery()
        )
        stmt = (
            select(PracticeSession, count)
            .where(
                PracticeSession.studentId == student_id,
                PracticeSession.sessionType == session_type,
                PracticeSession.status.in_(("in_progress", "submitting")),
            )
            .order_by(PracticeSession.startedAt.desc(), PracticeSession.practiceId.desc())
        )
        return [
            replace(_session_state(row), question_count=total)
            for row, total in self.session.execute(stmt)
            if total
        ]

    def list_history(
        self,
        student_id: str,
        session_type: str | None = None,
    ) -> Sequence[PracticeSessionState]:
        """只返回已提交会话，按交卷时间倒序（FR-021 / FR-039）。"""
        stmt = select(PracticeSession).where(
            PracticeSession.studentId == student_id,
            PracticeSession.status == "submitted",
        )
        if session_type:
            stmt = stmt.where(PracticeSession.sessionType == session_type)
        stmt = stmt.order_by(
            PracticeSession.submittedAt.desc(),
            PracticeSession.startedAt.desc(),
        )
        return [_session_state(row) for row in self.session.scalars(stmt).all()]

    # ------------------------------------------------------------- 写入
    def create_session(self, draft: SessionDraft, questions: Sequence[Question]) -> None:
        """同一事务写入会话与题目快照。"""
        try:
            self.session.add(
                PracticeSession(
                    practiceId=draft.practice_id,
                    studentId=draft.student_id,
                    courseId=draft.course_id,
                    courseTitle=draft.course_title,
                    chapterId=draft.chapter_id,
                    videoIds=list(draft.video_ids),
                    sessionType=draft.session_type,
                    status=draft.status,
                    startedAt=draft.started_at,
                    submitStartedAt=None,
                )
            )
            for question in questions:
                self.session.add(
                    PracticeQuestion(
                        questionId=question.id,
                        practiceId=draft.practice_id,
                        videoId=question.videoId,
                        questionType=question.type.value,
                        content=question_content(question),
                        referenceAnswer=question.referenceAnswer,
                        explanation=question.explanation,
                        points=float(question.points),
                    )
                )
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def get_questions(self, practice_id: str) -> Sequence[Question]:
        stmt = (
            select(PracticeQuestion)
            .where(PracticeQuestion.practiceId == practice_id)
            .order_by(PracticeQuestion.questionId)
        )
        return [row_to_question(row) for row in self.session.scalars(stmt).all()]

    def get_answers(self, practice_id: str) -> Mapping[str, AnswerState]:
        stmt = select(PracticeAnswer).where(PracticeAnswer.practiceId == practice_id)
        return {
            row.questionId: AnswerState(
                question_id=row.questionId,
                answer=row.answerContent,
                is_correct=bool(row.isCorrect),
                score=row.score,
                max_score=row.maxScore,
                feedback=row.feedback,
                grading_status=row.gradingStatus,
            )
            for row in self.session.scalars(stmt).all()
        }

    def try_claim_submission(
        self,
        practice_id: str,
        started_at: datetime,
        lease_seconds: int,
    ) -> bool:
        """原子抢占提交锁。

        - ``in_progress``：直接抢占为 ``submitting``；
        - ``submitting`` 且 ``submit_started_at`` 早于租约截止：回收旧锁；
        - ``submitted`` 或租约仍有效：返回 False。
        """
        cutoff = started_at - timedelta(seconds=max(int(lease_seconds), 0))
        stmt = (
            update(PracticeSession)
            .where(PracticeSession.practiceId == practice_id)
            .where(
                or_(
                    PracticeSession.status == "in_progress",
                    and_(
                        PracticeSession.status == "submitting",
                        or_(
                            PracticeSession.submitStartedAt.is_(None),
                            PracticeSession.submitStartedAt < cutoff,
                        ),
                    ),
                )
            )
            .values(status="submitting", submitStartedAt=started_at)
        )
        try:
            result = self.session.execute(stmt)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        return bool(result.rowcount == 1)

    def release_submission(self, practice_id: str, started_at: datetime) -> None:
        """释放本次请求持有的提交锁；锁已不是本次请求时不做任何事。"""
        stmt = (
            update(PracticeSession)
            .where(
                PracticeSession.practiceId == practice_id,
                PracticeSession.status == "submitting",
                PracticeSession.submitStartedAt == started_at,
            )
            .values(status="in_progress", submitStartedAt=None)
        )
        try:
            self.session.execute(stmt)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise

    def complete_session(
        self,
        practice_id: str,
        answers: Sequence[AnswerDraft],
        totals: SessionTotals,
        *,
        expected_submit_started_at: datetime,
    ) -> None:
        """校验提交锁后更新汇总并批量写入作答；唯一约束冲突转领域异常。"""
        session = self.session.get(
            PracticeSession,
            practice_id,
            populate_existing=True,
        )
        if session is None:
            raise NotFoundError("练习不存在")
        if (
            session.status != "submitting"
            or session.submitStartedAt != expected_submit_started_at
        ):
            # 锁已被其他请求回收/完成，旧请求不能覆盖新结果。
            raise DuplicatePracticeSubmission("提交锁已失效")

        session.status = "submitted"
        session.submittedAt = totals.submitted_at
        session.submitStartedAt = None
        session.totalScore = totals.total_score
        session.fullScore = totals.full_score
        session.correctCount = totals.correct_count
        session.questionCount = totals.question_count

        for draft in answers:
            self.session.add(
                PracticeAnswer(
                    answerId=new_id("a"),
                    practiceId=practice_id,
                    questionId=draft.question_id,
                    studentId=session.studentId,
                    answerContent=draft.answer,
                    isCorrect=draft.is_correct,
                    score=draft.score,
                    maxScore=draft.max_score,
                    feedback=draft.feedback,
                    gradingStatus=draft.grading_status,
                    rubricResult=draft.rubric_result,
                )
            )

        try:
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise DuplicatePracticeSubmission(str(exc)) from exc
        except Exception:
            self.session.rollback()
            raise

    # ------------------------------------------------------------- 视频元数据
    def list_videos(self) -> Sequence[VideoView]:
        """全部视频（含标题、时长、视频内容与摘要）。

        产品确认默认全部视频视为已看完，不再按 ``student_video_progress`` 过滤。
        """
        stmt = select(Video).order_by(Video.courseId, Video.sortOrder, Video.videoId)
        return [_video_view(row) for row in self.session.scalars(stmt).all()]

    def list_course_videos(self, course_id: str) -> Sequence[VideoView]:
        """课程下全部视频（含摘要），供章节考试聚合出题（FR-036）。"""
        stmt = (
            select(Video)
            .where(Video.courseId == course_id)
            .order_by(Video.sortOrder, Video.videoId)
        )
        return [_video_view(row) for row in self.session.scalars(stmt).all()]

    def list_purchased_course_ids(self, student_id: str) -> Sequence[str]:
        """学员已购课程 ID（本地 student_course 同步表）。"""
        stmt = (
            select(StudentCourse.courseId)
            .where(StudentCourse.studentId == student_id)
            .distinct()
        )
        return [course_id for course_id in self.session.scalars(stmt).all() if course_id]

    def list_purchased_courses(self, student_id: str) -> Sequence[CourseView]:
        """学员已购课程；课程/视频信息缺失时保留课程 ID 并返回空标题。"""
        stmt = (
            select(
                StudentCourse.courseId,
                Course.title,
                Course.coverUrl,
                Course.description,
                Course.durationMinutes,
                Course.sortOrder,
                func.count(distinct(Video.videoId)).label("video_count"),
                func.coalesce(func.sum(Video.durationSeconds), 0).label("duration_seconds"),
                func.count(distinct(Video.chapterId)).label("chapter_count"),
            )
            .select_from(StudentCourse)
            .outerjoin(Course, Course.courseId == StudentCourse.courseId)
            .outerjoin(Video, Video.courseId == StudentCourse.courseId)
            .where(StudentCourse.studentId == student_id)
            .group_by(
                StudentCourse.courseId,
                Course.title,
                Course.coverUrl,
                Course.description,
                Course.durationMinutes,
                Course.sortOrder,
            )
            .order_by(func.coalesce(Course.sortOrder, 0), StudentCourse.courseId)
        )
        rows = self.session.execute(stmt).all()
        return [
            CourseView(
                course_id=row[0],
                title=row[1] or "",
                cover=row[2] or "",
                description=row[3] or "",
                video_count=int(row[6] or 0),
                duration_seconds=int(row[7] or 0) or int(row[4] or 0) * 60,
                chapter_count=int(row[8] or 0),
            )
            for row in rows
        ]

    def get_videos(self, video_ids: Sequence[str]) -> Mapping[str, VideoView]:
        ids = [video_id for video_id in video_ids if video_id]
        if not ids:
            return {}
        stmt = select(Video).where(Video.videoId.in_(ids))
        return {row.videoId: _video_view(row) for row in self.session.scalars(stmt).all()}

    def get_course_title(self, course_id: str | None) -> str | None:
        if not course_id:
            return None
        course = self.session.get(Course, course_id)
        return course.title if course is not None else None

    def has_chapter(self, chapter_id: str) -> bool:
        return self.session.get(Chapter, chapter_id) is not None


def _session_state(row: PracticeSession) -> PracticeSessionState:
    return PracticeSessionState(
        practice_id=row.practiceId,
        student_id=row.studentId,
        course_id=row.courseId,
        course_title=row.courseTitle,
        chapter_id=row.chapterId,
        session_type=row.sessionType,
        status=row.status,
        started_at=row.startedAt,
        submitted_at=row.submittedAt,
        submit_started_at=row.submitStartedAt,
        total_score=row.totalScore,
        full_score=row.fullScore,
        correct_count=row.correctCount,
        question_count=row.questionCount,
    )


def _video_view(row: Video) -> VideoView:
    return VideoView(
        video_id=row.videoId,
        chapter_id=row.chapterId,
        course_id=row.courseId,
        title=row.title,
        duration_seconds=int(row.durationSeconds or 0),
        content_md=row.contentMd or "",
        summary=row.summary or "",
    )
