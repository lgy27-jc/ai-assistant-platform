"""Add practice_review audit table for manual re-grading.

Revision ID: 0004_practice_review
Revises: 0003_rubric_result
Create Date: 2026-12-13

只新增表，不改历史作答；补评写入由 `scripts/regrade.py` 负责，
且与作答更新、会话汇总同事务提交。
"""

import sqlalchemy as sa
from alembic import op

revision = "0004_practice_review"
down_revision = "0003_rubric_result"
branch_labels = None
depends_on = None


def _has_table() -> bool:
    return sa.inspect(op.get_bind()).has_table("practice_review")


def upgrade() -> None:
    if _has_table():
        return
    op.create_table(
        "practice_review",
        sa.Column("review_id", sa.String(64), primary_key=True),
        sa.Column("operation_id", sa.String(64), nullable=False),
        sa.Column("answer_id", sa.String(64), nullable=False),
        sa.Column("practice_id", sa.String(64), nullable=False),
        sa.Column("question_id", sa.String(64), nullable=False),
        sa.Column("reviewer", sa.String(64), nullable=False),
        sa.Column("host_user", sa.String(64), nullable=False),
        sa.Column("score_before", sa.Numeric(6, 2), nullable=True),
        sa.Column("score_after", sa.Numeric(6, 2), nullable=False),
        sa.Column("status_before", sa.String(16), nullable=False),
        sa.Column("status_after", sa.String(16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("operation_id", name="uq_practice_review_operation"),
    )
    op.create_index("ix_practice_review_answer_id", "practice_review", ["answer_id"])
    op.create_index("ix_practice_review_practice_id", "practice_review", ["practice_id"])


def downgrade() -> None:
    if _has_table():
        op.drop_table("practice_review")
