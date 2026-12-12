"""数据库模型单测： camelCase 属性 → snake_case 列。"""

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

import shared.infrastructure.db.models  # noqa: F401  注册全部表
from shared.infrastructure.db.base import Base
from shared.infrastructure.db.models.business import PracticeSession


def test_all_tables_registered():
    expected = {
        "lead",
        "practice_session",
        "practice_question",
        "practice_answer",
        "conversation_message",
        "course",
        "chapter",
        "video",
        "video_annotation",
        "student",
        "student_course",
        "student_video_progress",
    }
    assert expected <= set(Base.metadata.tables)


def test_practice_session_roundtrip_and_columns():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(
            PracticeSession(
                practiceId="pr_1",
                studentId="stu_1",
                courseTitle="机器学习",
                videoIds=["v1", "v2"],
                sessionType="practice",
            )
        )
        session.commit()

    with Session(engine) as session:
        stored = session.get(PracticeSession, "pr_1")
        assert stored.studentId == "stu_1"
        assert stored.videoIds == ["v1", "v2"]
        assert stored.sessionType == "practice"
        assert stored.status == "in_progress"

    columns = {c["name"] for c in inspect(engine).get_columns("practice_session")}
    assert {"practice_id", "student_id", "video_ids", "session_type", "submit_started_at"} <= columns
