"""initial schema（基线：与 shared/infrastructure/db/models 完全一致）

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-10

说明：首版基线直接用 metadata.create_all 建表，避免手写 12 张表容易漏字段。
之后的增量变更请用 `alembic revision --autogenerate -m "..."` 生成差异迁移。
"""

from alembic import op

import shared.infrastructure.db.models  # noqa: F401  注册全部表
from shared.infrastructure.db.base import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
