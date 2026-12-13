"""本平台自身产生的业务数据表。

命名约定：Python 属性用 camelCase（与 API 契约、领域模型一致），
数据库列名用 snake_case（符合 SQL 习惯）。

组员须知：模型由组长统一维护，**不要直接改这个文件**；缺字段请提需求。
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, LongText, utcnow


class Lead(Base):
    """售前线索。"""

    __tablename__ = "lead"

    leadId: Mapped[str] = mapped_column("lead_id", String(64), primary_key=True)
    name: Mapped[str | None] = mapped_column(String(64))
    phone: Mapped[str | None] = mapped_column(String(32), index=True)
    wechat: Mapped[str | None] = mapped_column(String(64))
    direction: Mapped[str | None] = mapped_column(String(64), index=True)
    job: Mapped[str | None] = mapped_column(String(64))
    remark: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32), default="sales")
    status: Mapped[str] = mapped_column(String(32), default="new", index=True)
    conversationId: Mapped[str | None] = mapped_column("conversation_id", String(64), index=True)
    vipReported: Mapped[bool] = mapped_column("vip_reported", Boolean, default=False)
    createdAt: Mapped[datetime] = mapped_column("created_at", DateTime, default=utcnow)
    updatedAt: Mapped[datetime] = mapped_column(
        "updated_at", DateTime, default=utcnow, onupdate=utcnow
    )


class PracticeSession(Base):
    """一次练习或章节考试会话。

    `sessionType`：practice（练习）/ chapter_exam（章节考试）。
    `status`：in_progress / submitting / submitted（submitting 为内部提交锁，
    历史只展示 submitted；对外详情映射回 in_progress）。
    """

    __tablename__ = "practice_session"
    __table_args__ = (
        # 每日限额（FR-040）按学生 + 类型 + 起始时间统计
        Index("ix_practice_session_quota", "student_id", "session_type", "started_at"),
    )

    practiceId: Mapped[str] = mapped_column("practice_id", String(64), primary_key=True)
    studentId: Mapped[str] = mapped_column("student_id", String(64), index=True)
    courseId: Mapped[str | None] = mapped_column("course_id", String(64), index=True)
    courseTitle: Mapped[str | None] = mapped_column("course_title", String(128))
    chapterId: Mapped[str | None] = mapped_column("chapter_id", String(64), index=True)
    videoIds: Mapped[Any] = mapped_column("video_ids", JSON, default=list)
    sessionType: Mapped[str] = mapped_column(
        "session_type", String(32), default="practice", index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="in_progress", index=True)
    startedAt: Mapped[datetime] = mapped_column("started_at", DateTime, default=utcnow)
    submittedAt: Mapped[datetime | None] = mapped_column("submitted_at", DateTime)
    # 提交锁开始时间：用于并发抢占与超时回收；不对外暴露
    submitStartedAt: Mapped[datetime | None] = mapped_column("submit_started_at", DateTime)
    totalScore: Mapped[float | None] = mapped_column(
        "total_score", Numeric(8, 2, asdecimal=False)
    )
    fullScore: Mapped[float | None] = mapped_column("full_score", Numeric(8, 2, asdecimal=False))
    correctCount: Mapped[int | None] = mapped_column("correct_count", Integer)
    questionCount: Mapped[int | None] = mapped_column("question_count", Integer)


class PracticeQuestion(Base):
    """题目与参考答案（`points` 为 100 分制下该题满分，由 practice 统一分配）。"""

    __tablename__ = "practice_question"
    __table_args__ = (Index("ix_practice_question_practice_type", "practice_id", "question_type"),)

    questionId: Mapped[str] = mapped_column("question_id", String(64), primary_key=True)
    practiceId: Mapped[str] = mapped_column("practice_id", String(64), index=True)
    videoId: Mapped[str | None] = mapped_column("video_id", String(64), index=True)
    questionType: Mapped[str] = mapped_column("question_type", String(32), index=True)
    content: Mapped[Any] = mapped_column(JSON)
    referenceAnswer: Mapped[Any] = mapped_column("reference_answer", JSON)
    explanation: Mapped[str | None] = mapped_column(LongText)
    # 由练习编排者用 shared 的 100 分制分配器赋值
    points: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    createdAt: Mapped[datetime] = mapped_column("created_at", DateTime, default=utcnow)


class PracticeAnswer(Base):
    """逐题作答与判分结果。

    `gradingStatus`：auto（自动判分完成）/ manual（转人工）/ failed（批改异常）。
    """

    __tablename__ = "practice_answer"
    __table_args__ = (
        UniqueConstraint("practice_id", "question_id", name="uq_practice_answer_question"),
    )

    answerId: Mapped[str] = mapped_column("answer_id", String(64), primary_key=True)
    practiceId: Mapped[str] = mapped_column("practice_id", String(64), index=True)
    questionId: Mapped[str] = mapped_column("question_id", String(64), index=True)
    studentId: Mapped[str] = mapped_column("student_id", String(64), index=True)
    answerContent: Mapped[Any] = mapped_column("answer_content", JSON)
    isCorrect: Mapped[bool] = mapped_column("is_correct", Boolean, default=False)
    score: Mapped[float | None] = mapped_column(Numeric(6, 2, asdecimal=False))
    maxScore: Mapped[float | None] = mapped_column("max_score", Numeric(6, 2, asdecimal=False))
    feedback: Mapped[str | None] = mapped_column(LongText)
    rubricResult: Mapped[dict[str, Any] | None] = mapped_column("rubric_result", JSON(none_as_null=True))
    gradingStatus: Mapped[str] = mapped_column(
        "grading_status", String(16), default="auto", index=True
    )
    answeredAt: Mapped[datetime] = mapped_column("answered_at", DateTime, default=utcnow)


class ConversationMessage(Base):
    """售前咨询与助教答疑的统一会话记录。

    `source`：sales / teaching。
    `sources`：助教溯源的 JSON 数组（FR-009），客服可留空。
    `meta`（列名 metadata）：可选的意图/方向/岗位等上下文。
    """

    __tablename__ = "conversation_message"
    __table_args__ = (Index("ix_conversation_source_time", "source", "create_time"),)

    messageId: Mapped[str] = mapped_column("message_id", String(64), primary_key=True)
    conversationId: Mapped[str] = mapped_column("conversation_id", String(64), index=True)
    userId: Mapped[str | None] = mapped_column("user_id", String(64), index=True)
    role: Mapped[str] = mapped_column(String(16))
    message: Mapped[str] = mapped_column(LongText)
    source: Mapped[str] = mapped_column(String(16), index=True)
    sources: Mapped[Any | None] = mapped_column(JSON, nullable=True)
    meta: Mapped[Any | None] = mapped_column("metadata", JSON, nullable=True)
    createTime: Mapped[datetime] = mapped_column("create_time", DateTime, default=utcnow, index=True)
