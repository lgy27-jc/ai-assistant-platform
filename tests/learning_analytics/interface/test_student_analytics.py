from datetime import datetime

import pytest

from scripts.seed_demo import _basic_records, _practice_records
from shared.infrastructure.db.models import (
    Chapter,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)


def data_for(client, student_id):
    response = client.get(f"/api/v1/analytics/student/{student_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0
    return body["data"]


def test_seed_uses_question_chapters_and_weight_normalized_subjective_scores(
    client, db_session, fake_llm
):
    db_session.add_all([*_basic_records(), *_practice_records()])
    db_session.commit()
    fake_llm.set_responses(['{"reason":"建议复习函数与异常处理。"}'])

    result = data_for(client, "stu_1")
    profile = result["profile"]
    assert profile["courseCount"] == 2
    assert profile["completedVideoCount"] == 5
    assert profile["totalVideoCount"] == 6
    assert profile["overallAccuracy"] == pytest.approx(7 / 12)
    assert profile["subjectiveAverageScore"] == pytest.approx(3.4 / 6)
    assert profile["lastActiveAt"].endswith("+08:00")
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
                    answeredAt=datetime(2026, 12, 9, 15, 58),
                ),
            ]
        )
    db_session.commit()
    fake_llm.set_responses(["不是 JSON"])

    result = data_for(client, "s")
    assert result["profile"]["overallAccuracy"] == 0
    assert result["profile"]["subjectiveAverageScore"] == 0
    assert result["profile"]["lastActiveAt"] == "2026-12-09T23:58:00+08:00"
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
            "completedVideoCount": 0,
            "totalVideoCount": 0,
            "overallAccuracy": None,
            "subjectiveAverageScore": None,
            "lastActiveAt": None,
        },
        "masteryTrend": [],
        "weakPoints": [],
    }
    assert not fake_llm.calls
