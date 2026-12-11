"""练习/章节考试的 SQLAlchemy 仓储。

只负责持久化与查询，不承载业务规则；事务边界由 application 层显式 commit。
"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from contexts.self_practice.domain.ports import Question
from contexts.self_practice.domain.question_view import question_content
from shared.common.exception import BadRequestError
from shared.infrastructure.db.base import china_today_start_utc
from shared.infrastructure.db.models.business import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.db.models.sync_cache import (
    Chapter,
    Course,
    StudentVideoProgress,
    Video,
)


class PracticeRepository:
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

    def get_session(self, practice_id: str) -> PracticeSession | None:
        return self.session.get(PracticeSession, practice_id)

    def list_history(
        self,
        student_id: str,
        session_type: str | None = None,
    ) -> list[PracticeSession]:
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
        return list(self.session.scalars(stmt).all())

    # ------------------------------------------------------------- 写入
    def add_session(self, session: PracticeSession) -> None:
        self.session.add(session)

    def add_questions(self, questions: Sequence[Question], practice_id: str) -> None:
        for question in questions:
            self.session.add(
                PracticeQuestion(
                    questionId=question.id,
                    practiceId=practice_id,
                    videoId=question.videoId,
                    questionType=question.type.value,
                    content=question_content(question),
                    referenceAnswer=question.referenceAnswer,
                    explanation=question.explanation,
                    points=float(question.points),
                )
            )

    def add_answers(self, answers: Sequence[PracticeAnswer]) -> None:
        self.session.add_all(list(answers))

    def commit(self) -> None:
        self.session.commit()

    def rollback(self) -> None:
        self.session.rollback()

    # ------------------------------------------------------------- 读取
    def get_questions(self, practice_id: str) -> list[PracticeQuestion]:
        stmt = (
            select(PracticeQuestion)
            .where(PracticeQuestion.practiceId == practice_id)
            .order_by(PracticeQuestion.questionId)
        )
        return list(self.session.scalars(stmt).all())

    def get_answers(self, practice_id: str) -> list[PracticeAnswer]:
        stmt = select(PracticeAnswer).where(PracticeAnswer.practiceId == practice_id)
        return list(self.session.scalars(stmt).all())

    # ------------------------------------------------------------- 视频元数据
    def list_completed_videos(
        self,
        student_id: str,
        course_id: str | None = None,
    ) -> list[Video]:
        """该生已学完的视频（含标题、时长、视频内容与摘要）。"""
        completed_video_ids = select(StudentVideoProgress.videoId).where(
            StudentVideoProgress.studentId == student_id,
            StudentVideoProgress.completedAt.is_not(None),
        )
        stmt = select(Video).where(Video.videoId.in_(completed_video_ids))
        if course_id:
            stmt = stmt.where(Video.courseId == course_id)
        stmt = stmt.order_by(Video.sortOrder, Video.videoId)
        return list(self.session.scalars(stmt).all())

    def get_videos(self, video_ids: Sequence[str]) -> dict[str, Video]:
        ids = [video_id for video_id in video_ids if video_id]
        if not ids:
            return {}
        stmt = select(Video).where(Video.videoId.in_(ids))
        return {video.videoId: video for video in self.session.scalars(stmt).all()}

    def get_course(self, course_id: str | None) -> Course | None:
        if not course_id:
            return None
        return self.session.get(Course, course_id)

    def assert_videos_in_chapter(
        self,
        video_ids: Sequence[str],
        *,
        chapter_id: str,
        course_id: str | None,
    ) -> None:
        """章节考试出卷时校验视频是否属于该章/该课程。

        兼容两种口径：
        - 章内考试：``chapterId`` 是真实章节，校验视频章节；
        - 课程级考试：需求示例里 ``chapterId`` 可能与 ``courseId`` 相同，
          此时只校验课程归属。

        视频或章节在本地缓存中不存在时以请求 payload 为准（前端课程接口可能是
        实时数据）；存在但归属不一致时拒绝，避免把别章内容混进本场考试。
        """
        check_chapter = bool(chapter_id) and chapter_id != course_id
        if check_chapter and self.session.get(Chapter, chapter_id) is None:
            # 本地没有该章缓存，无法可靠校验，信任前端传来的章节信息。
            check_chapter = False

        videos = self.get_videos(video_ids)
        for video in videos.values():
            if check_chapter and video.chapterId and video.chapterId != chapter_id:
                raise BadRequestError("视频不属于本次章节考试")
            if course_id and video.courseId and video.courseId != course_id:
                raise BadRequestError("视频不属于本次课程的章节考试")
