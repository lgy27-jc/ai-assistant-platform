"""self_practice 定义的领域端口与共享类型（消费者驱动契约）。

出题 / 批改生产者实现这里的端口；练习编排者只依赖本文件。
字段名与 API 契约保持一致（camelCase），避免前后端二次映射。
"""

from enum import Enum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class QuestionType(str, Enum):
    INDEFINITE = "indefinite"
    ESSAY = "essay"
    CODE = "code"
    SCENARIO = "scenario"


class Option(BaseModel):
    label: str
    text: str


class Question(BaseModel):
    id: str
    type: QuestionType
    stem: str
    options: list[Option] = Field(default_factory=list)
    code: str | None = None
    blanks: int = 0
    scenario: str | None = None
    referenceAnswer: Any = None
    explanation: str = ""
    videoId: str | None = None


class VideoRef(BaseModel):
    videoId: str


class VideoSummary(BaseModel):
    videoId: str
    title: str
    summary: str


class QuestionCounts(BaseModel):
    indefinite: int = 0
    essay: int = 0
    code: int = 0
    scenario: int = 0


class GradeResult(BaseModel):
    questionId: str
    isCorrect: bool
    score: float
    feedback: str = ""
    reference: str | None = None


class QuestionGenerationPort(Protocol):
    """出题生产者实现：题量规划、按视频出题、章节考试出题。"""

    def plan_counts(
        self,
        contentLength: int,
        *,
        hasCodeBlock: bool = False,
        chapterExam: bool = False,
    ) -> QuestionCounts:
        ...

    def generate_by_video(
        self,
        *,
        studentId: str,
        courseDocument: str,
        videos: list[VideoRef],
    ) -> list[Question]:
        ...

    def generate_chapter_exam(
        self,
        *,
        studentId: str,
        chapterId: str,
        courseId: str,
        courseTitle: str,
        videos: list[VideoSummary],
    ) -> list[Question]:
        ...


class GradingPort(Protocol):
    """批改生产者实现：单题判分。"""

    def grade(
        self,
        *,
        practiceId: str,
        question: Question,
        answer: Any,
    ) -> GradeResult:
        ...
