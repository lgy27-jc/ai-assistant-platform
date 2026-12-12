"""add practice_session.submit_started_at

Revision ID: 0002_submit_started_at
Revises: 0001_initial
Create Date: 2026-12-11

0001 使用 metadata.create_all 基线；若从空库执行，0001 已包含该列，
因此这里先 inspect 再 add，避免重复列。已有库则补列。
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_submit_started_at"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns(bind) -> set[str]:
    return {column["name"] for column in sa.inspect(bind).get_columns("practice_session")}


def upgrade() -> None:
    bind = op.get_bind()
    if "submit_started_at" not in _columns(bind):
        op.add_column(
            "practice_session",
            sa.Column("submit_started_at", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "submit_started_at" in _columns(bind):
        op.drop_column("practice_session", "submit_started_at")
