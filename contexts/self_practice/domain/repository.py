"""self_practice 领域仓储端口与跨层 DTO。

application 只依赖本文件；infrastructure 实现本端口。
这样 application/domain 不再 import SQLAlchemy、ORM 模型或具体仓储。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

from contracts.practice import Question


@dataclass(frozen=True)
class VideoView:
    """视频缓存读模型（出题/会话上下文解析所需字段）。"""

    video_id: str
    chapter_id: str | None
    course_id: str | None
    title: str
    duration_seconds: int
    content_md: str
    summary: str


@dataclass(frozen=True)
class CourseView:
    """本地已购课程读模型（student_course + course/video 聚合）。"""

    course_id: str
    title: str = ""
    cover: str = ""
    description: str = ""
    video_count: int = 0
    duration_seconds: int = 0
    chapter_count: int = 0


@dataclass(frozen=True)
class PracticeSessionState:
    """练习会话读模型（application 不接触 ORM 实体）。"""

    practice_id: str
    student_id: str
    course_id: str | None
    course_title: str | None
    chapter_id: str | None
    session_type: str
    status: str
    started_at: datetime
    submitted_at: datetime | None
    submit_started_at: datetime | None
    total_score: float | None
    full_score: float | None
    correct_count: int | None
    question_count: int | None


@dataclass(frozen=True)
class AnswerState:
    """已落库作答的读模型（详情/学情使用）。"""

    question_id: str
    answer: Any
    is_correct: bool
    score: float | None
    max_score: float | None
    feedback: str | None
    grading_status: str


@dataclass(frozen=True)
class AnswerDraft:
    """待落库的逐题判分结果（由 application 生成，infrastructure 持久化）。"""

    question_id: str
    answer: Any
    is_correct: bool
    score: float | None
    max_score: float
    feedback: str
    grading_status: str
    rubric_result: dict[str, Any] | None = None


@dataclass(frozen=True)
class SessionDraft:
    """新建练习会话（practice + questions 同事务写入）。"""

    practice_id: str
    student_id: str
    course_id: str | None
    course_title: str | None
    chapter_id: str | None
    video_ids: list[str]
    session_type: str
    started_at: datetime
    status: str = "in_progress"


@dataclass(frozen=True)
class SessionTotals:
    """提交后写回的整卷汇总。"""

    total_score: float
    full_score: float
    correct_count: int
    question_count: int
    submitted_at: datetime


class DuplicatePracticeSubmission(Exception):
    """唯一约束冲突：同一练习/题目被重复提交。"""


class PracticeRepositoryPort(Protocol):
    """练习仓储端口（application 的唯一持久化依赖）。"""

    def count_today_sessions(self, student_id: str, session_type: str) -> int: ...

    def get_session(self, practice_id: str) -> PracticeSessionState | None: ...

    def list_unfinished(
        self, student_id: str, session_type: str
    ) -> Sequence[PracticeSessionState]: ...

    def list_history(
        self,
        student_id: str,
        session_type: str | None = None,
    ) -> Sequence[PracticeSessionState]: ...

    def create_session(self, draft: SessionDraft, questions: Sequence[Question]) -> None: ...

    def get_questions(self, practice_id: str) -> Sequence[Question]: ...

    def get_answers(self, practice_id: str) -> Mapping[str, AnswerState]: ...

    def try_claim_submission(
        self,
        practice_id: str,
        started_at: datetime,
        lease_seconds: int,
    ) -> bool:
        """原子抢占提交锁：in_progress 或租约已过期的 submitting 可抢占。"""
        ...

    def release_submission(self, practice_id: str, started_at: datetime) -> None:
        """提交失败/超时后释放本次请求持有的锁；不是本次锁时不做任何事。"""
        ...

    def complete_session(
        self,
        practice_id: str,
        answers: Sequence[AnswerDraft],
        totals: SessionTotals,
        *,
        expected_submit_started_at: datetime,
    ) -> None: ...

    def list_videos(self) -> Sequence[VideoView]: ...

    def list_course_videos(self, course_id: str) -> Sequence[VideoView]: ...

    def list_purchased_course_ids(self, student_id: str) -> Sequence[str]:
        """该学员在本地同步的已购课程 ID（student_course）。"""
        ...

    def list_purchased_courses(self, student_id: str) -> Sequence[CourseView]:
        """该学员在本地同步的已购课程（含课程/视频聚合信息）。"""
        ...

    def get_videos(self, video_ids: Sequence[str]) -> Mapping[str, VideoView]: ...

    def get_course_title(self, course_id: str | None) -> str | None: ...

    def has_chapter(self, chapter_id: str) -> bool: ...
