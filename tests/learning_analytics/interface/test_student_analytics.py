from datetime import datetime, timezone

import pytest

from scripts.seed_demo import _basic_records, _practice_records
from shared.infrastructure.db.models import (
    Chapter,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    StudentVideoProgress,
)
from tests.learning_analytics.support import install_claimed_student_identity


@pytest.fixture(autouse=True)
def _trust_claimed_student(client, monkeypatch):
    install_claimed_student_identity(client, monkeypatch)


def data_for(client, student_id):
    response = client.get(f"/api/v1/analytics/student/{student_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    return body["data"]


def test_seed_uses_question_chapters_and_weight_normalized_subjective_scores(
    client, db_session, fake_llm
):
    records = _practice_records()
    latest = max(row.submittedAt for row in records if isinstance(row, PracticeSession))
    db_session.add_all([*_basic_records(), *records])
    db_session.commit()
    fake_llm.set_responses(['{"reason":"建议复习函数与异常处理。"}'])

    result = data_for(client, "stu_1")
    profile = result["profile"]
    assert profile["courseCount"] == 2
    assert profile["completedVideoCount"] is None
    assert profile["totalVideoCount"] == 6
    assert profile["overallAccuracy"] == pytest.approx(7 / 12)
    assert profile["subjectiveAverageScore"] == pytest.approx(3.4 / 6)
    assert profile["lastActiveAt"].endswith("+08:00")
    assert datetime.fromisoformat(profile["lastActiveAt"]).timestamp() == pytest.approx(
        latest.replace(tzinfo=timezone.utc).timestamp(), abs=1
    )
    assert len(result["masteryTrend"]) == 5
    assert result["weakPoints"] == [
        {
            "chapterId": "ch_py_2",
            "chapterTitle": "函数、异常与面向对象",
            "accuracy": 1 / 5,
            "reason": "建议复习函数与异常处理。",
        }
    ]


def test_stats_exclude_review_failures_drafts_and_other_students(client, db_session, fake_llm):
    submitted = datetime(2026, 12, 9, 16, 5)
    db_session.add_all(
        [
            Chapter(chapterId="ch", title="测试章"),
            PracticeSession(
                practiceId="graded",
                studentId="s",
                chapterId="ch",
                status="submitted",
                submittedAt=submitted,
            ),
            PracticeSession(
                practiceId="draft",
                studentId="s",
                chapterId="ch",
                status="in_progress",
                submittedAt=submitted,
            ),
        ]
    )
    for qid, practice, student, status, score, correct in [
        ("wrong", "graded", "s", "auto", 0, False),
        ("pending", "graded", "s", "manual", None, False),
        ("stale", "graded", "s", "manual", 0, False),
        ("failed", "graded", "s", "failed", 10, True),
        ("draft-q", "draft", "s", "auto", 10, True),
        ("other", "graded", "different-student", "auto", 10, True),
    ]:
        db_session.add_all(
            [
                PracticeQuestion(
                    practiceId=practice,
                    questionId=qid,
                    questionType="essay",
                    content={},
                    referenceAnswer="参考答案",
                    points=10,
                ),
                PracticeAnswer(
                    answerId=f"a-{qid}",
                    practiceId=practice,
                    studentId=student,
                    questionId=qid,
                    answerContent="",
                    isCorrect=correct,
                    score=score,
                    maxScore=10,
                    feedback="复习测试要点",
                    gradingStatus=status,
                    answeredAt=(
                        datetime(2026, 12, 12) if qid in {"other", "draft-q"}
                        else datetime(2026, 12, 9, 15, 58)
                    ),
                ),
            ]
        )
    db_session.commit()
    fake_llm.set_responses(["不是 JSON"])

    result = data_for(client, "s")
    assert result["profile"]["overallAccuracy"] == 0
    assert result["profile"]["subjectiveAverageScore"] == 0
    assert result["profile"]["lastActiveAt"] == "2026-12-10T00:05:00+08:00"
    assert result["masteryTrend"] == [
        {"chapterId": "ch", "chapterTitle": "测试章", "periodDate": "2026-12-10", "accuracy": 0}
    ]
    assert len(result["weakPoints"]) == 1
    assert result["weakPoints"][0]["chapterId"] == "ch"
    assert "建议回顾" in result["weakPoints"][0]["reason"]


def test_no_answers_has_empty_series_and_null_metrics(client, fake_llm):
    assert data_for(client, "no-records") == {
        "profile": {
            "courseCount": 0,
            "completedVideoCount": None,
            "totalVideoCount": 0,
            "overallAccuracy": None,
            "subjectiveAverageScore": None,
            "lastActiveAt": None,
        },
        "masteryTrend": [],
        "weakPoints": [],
    }
    assert not fake_llm.calls


def test_video_progress_does_not_affect_profile(client, db_session):
    records = _basic_records()
    progress = [row for row in records if isinstance(row, StudentVideoProgress)]
    assert progress
    db_session.add_all([row for row in records if not isinstance(row, StudentVideoProgress)])
    db_session.commit()
    before = data_for(client, "stu_1")
    assert before["profile"]["completedVideoCount"] is None
    assert before["profile"]["lastActiveAt"] is None
    db_session.add_all(progress)
    db_session.commit()
    assert data_for(client, "stu_1") == before


def test_last_activity_includes_submission_without_answers_only_for_owner(client, db_session):
    for key, student, status, day in [
        ("valid", "s", "submitted", 8),
        ("draft", "s", "in_progress", 9),
        ("locked", "s", "submitting", 10),
        ("other", "other", "submitted", 11),
    ]:
        db_session.add(
            PracticeSession(
                practiceId=key,
                studentId=student,
                status=status,
                submittedAt=datetime(2026, 12, day, 17),
            )
        )
    db_session.commit()
    profile = data_for(client, "s")["profile"]
    assert profile["lastActiveAt"] == "2026-12-09T01:00:00+08:00"
    assert profile["overallAccuracy"] is None
