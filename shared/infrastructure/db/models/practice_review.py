"""补评审计表（P4 单独交付，避免改动组长维护的 business.py）。

一次人工改分只追加一条记录，不允许原地覆盖；`operation_id` 唯一，
让同一次补评可重放而不重复改分。
"""

from datetime import datetime

from sqlalchemy import DateTime, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from shared.infrastructure.db.base import Base, utcnow


class PracticeReview(Base):
    __tablename__ = "practice_review"
    __table_args__ = (UniqueConstraint("operation_id", name="uq_practice_review_operation"),)

    reviewId: Mapped[str] = mapped_column("review_id", String(64), primary_key=True)
    operationId: Mapped[str] = mapped_column("operation_id", String(64))
    answerId: Mapped[str] = mapped_column("answer_id", String(64), index=True)
    practiceId: Mapped[str] = mapped_column("practice_id", String(64), index=True)
    questionId: Mapped[str] = mapped_column("question_id", String(64))
    reviewer: Mapped[str] = mapped_column(String(64))
    hostUser: Mapped[str] = mapped_column("host_user", String(64))
    scoreBefore: Mapped[float | None] = mapped_column(
        "score_before", Numeric(6, 2, asdecimal=False)
    )
    scoreAfter: Mapped[float] = mapped_column("score_after", Numeric(6, 2, asdecimal=False))
    statusBefore: Mapped[str] = mapped_column("status_before", String(16))
    statusAfter: Mapped[str] = mapped_column("status_after", String(16))
    reason: Mapped[str] = mapped_column(Text)
    reviewedAt: Mapped[datetime] = mapped_column("reviewed_at", DateTime, default=utcnow)
