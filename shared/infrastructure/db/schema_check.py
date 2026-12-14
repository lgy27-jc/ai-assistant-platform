"""开发环境表结构完整性检查（组长领域）。

`Base.metadata.create_all()` 只会创建缺失的表，**不会给已存在的表补新列**。
本地旧库（建库早于某次迁移）因此会在运行期报
``table practice_answer has no column named rubric_result`` 之类的 500。

本模块在启动时检查关键迁移引入的列/表是否齐全；缺失时给出明确的迁移命令，
让开发者先备份再升级，而不是带着残缺结构运行或由程序自动改数据。
"""
from __future__ import annotations

from sqlalchemy import Engine, inspect

# 每次模型加列/加表但旧库可能缺失时，在这里登记（与 alembic/versions 对应）。
_REQUIRED_COLUMNS: dict[str, tuple[str, ...]] = {
    "practice_answer": ("rubric_result",),  # 0003_rubric_result
    "practice_session": ("submit_started_at",),  # 0002_submit_started_at
}
_REQUIRED_TABLES: tuple[str, ...] = ("practice_review",)  # 0004_practice_review


def missing_schema_items(engine: Engine) -> list[str]:
    """返回缺失的 ``表.列`` 或 ``表`` 列表；为空表示结构完整。"""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    missing: list[str] = []
    for table in _REQUIRED_TABLES:
        if table not in existing_tables:
            missing.append(f"表 {table}")
    for table, columns in _REQUIRED_COLUMNS.items():
        if table not in existing_tables:
            # 整表都不存在时由 create_all 创建，不算“旧库缺列”。
            continue
        existing_columns = {col["name"] for col in inspector.get_columns(table)}
        for column in columns:
            if column not in existing_columns:
                missing.append(f"{table}.{column}")
    return missing
