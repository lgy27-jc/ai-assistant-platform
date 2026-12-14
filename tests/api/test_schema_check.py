"""旧库结构检查：确保 create_all 不补列的隐患能被启动检查捕获。"""

from __future__ import annotations

import sqlite3

from sqlalchemy import create_engine, text

from shared.infrastructure.db.schema_check import missing_schema_items


def _old_db(tmp_path, *, drop_column: bool = True, drop_table: bool = True):
    """构造一个旧结构库：practice_answer 缺 rubric_result、缺 practice_review。"""
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE practice_answer (
            id VARCHAR(64) PRIMARY KEY,
            practiceId VARCHAR(64),
            questionId VARCHAR(64),
            answer TEXT,
            score REAL
        );
        CREATE TABLE practice_session (
            practiceId VARCHAR(64) PRIMARY KEY,
            studentId VARCHAR(64)
        );
        """
    )
    if not drop_column:
        conn.execute("ALTER TABLE practice_answer ADD COLUMN rubric_result TEXT")
    if not drop_table:
        conn.execute("CREATE TABLE practice_review (reviewId VARCHAR(64) PRIMARY KEY)")
    conn.commit()
    conn.close()
    return path


def test_missing_items_detected_for_old_db(tmp_path):
    engine = create_engine(f"sqlite:///{_old_db(tmp_path)}")
    missing = missing_schema_items(engine)
    assert "practice_answer.rubric_result" in missing
    assert "practice_session.submit_started_at" in missing
    assert "表 practice_review" in missing


def test_create_all_does_not_add_column_to_existing_table(tmp_path):
    """回归根因：create_all 只建缺表，不给已有表补列。"""
    from shared.infrastructure.db.base import Base
    import shared.infrastructure.db.models  # noqa: F401

    path = _old_db(tmp_path)
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine)  # 应为 practice_review 建表，但不补 rubric_result
    cols = {row[1] for row in engine.connect().execute(text("PRAGMA table_info(practice_answer)"))}
    assert "rubric_result" not in cols, "create_all 不应给已有表补列"
    # 关键：缺列仍被识别（即使 create_all 已建齐缺失的表）
    assert "practice_answer.rubric_result" in missing_schema_items(engine)


def test_complete_db_has_no_missing_items(tmp_path):
    """全新建库结构应完整。"""
    from shared.infrastructure.db.base import Base
    import shared.infrastructure.db.models  # noqa: F401

    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    Base.metadata.create_all(engine)
    assert missing_schema_items(engine) == []
