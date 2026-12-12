"""Store internal rubric decisions alongside each answer."""

import sqlalchemy as sa
from alembic import op

revision = "0003_rubric_result"
down_revision = "0002_submit_started_at"
branch_labels = None
depends_on = None


def _has_column() -> bool:
    return any(
        column["name"] == "rubric_result"
        for column in sa.inspect(op.get_bind()).get_columns("practice_answer")
    )


def upgrade() -> None:
    if not _has_column():
        op.add_column("practice_answer", sa.Column("rubric_result", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _has_column():
        op.drop_column("practice_answer", "rubric_result")
