from datetime import datetime
from unittest.mock import Mock

import pytest

from shared.common.exception import LLMUnavailableError
from shared.infrastructure.db.models import (
    Chapter,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
    Video,
)
from shared.infrastructure.dependencies import LazyLLM, lazy_llm_dep
from tests.learning_analytics.support import install_claimed_student_identity

URL = "/api/v1/analytics/student/learner"


@pytest.fixture(autouse=True)
def _trust_claimed_student(client, monkeypatch):
    install_claimed_student_identity(client, monkeypatch)


def add_result(
    db,
    key,
    *,
    status="auto",
    chapter=None,
    video=None,
    correct=False,
    feedback="复习定义",
    session_type="practice",
):
    db.add_all(
        [
            PracticeSession(
                practiceId=key,
                studentId="learner",
                chapterId=chapter,
                sessionType=session_type,
                status="submitted",
                submittedAt=datetime(2026, 12, 10, 17),
            ),
            PracticeQuestion(
                practiceId=key,
                questionId=key,
                videoId=video,
                questionType="essay",
                content={},
                referenceAnswer="定义",
                points=10,
            ),
            PracticeAnswer(
                practiceId=key,
                questionId=key,
                answerId=key,
                studentId="learner",
                gradingStatus=status,
                answerContent="回答",
                maxScore=10,
                feedback=feedback,
                score=None if status == "manual" else (10 if correct else 0),
                isCorrect=correct,
            ),
        ]
    )
    db.commit()


@pytest.mark.parametrize("case", ["empty", "manual", "strong", "no_feedback"])
def test_report_does_not_load_unneeded_model(client, db_session, case):
    provider = Mock(side_effect=LLMUnavailableError("offline"))
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(provider)
    if case != "empty":
        add_result(
            db_session,
            "one",
            chapter="ch",
            correct=case == "strong",
            status="manual" if case == "manual" else "auto",
            feedback="" if case == "no_feedback" else "反馈",
        )
    response = client.get(URL)
    assert response.status_code == 200
    data = response.json()["data"]
    provider.assert_not_called()
    if case in {"empty", "manual"}:
        assert data["profile"]["overallAccuracy"] is None
        assert data["profile"]["subjectiveAverageScore"] is None
        assert data["masteryTrend"] == data["weakPoints"] == []
    elif case == "strong":
        assert data["profile"]["overallAccuracy"] == 1
        assert data["weakPoints"] == []
    else:
        assert "建议回顾" in data["weakPoints"][0]["reason"]


@pytest.mark.parametrize("mode", ["unavailable", "timeout"])
def test_known_sources_and_chapter_exam_survive_model_failure(client, db_session, fake_llm, mode):
    db_session.add(Video(videoId="v", chapterId="b", title="B"))
    add_result(db_session, "exam", chapter="a", session_type="chapter_exam")
    add_result(db_session, "practice", video="v")
    add_result(db_session, "unknown", correct=True)
    provider = Mock(return_value=fake_llm)
    if mode == "unavailable":
        provider.side_effect = LLMUnavailableError("offline")
    else:
        fake_llm.responder = Mock(side_effect=TimeoutError)
    client.app.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(provider)
    response = client.get(URL)
    assert response.status_code == 200
    provider.assert_called_once_with()
    data = response.json()["data"]
    assert data["profile"]["overallAccuracy"] == pytest.approx(1 / 3)
    assert [(p["periodDate"], p["chapterId"]) for p in data["masteryTrend"]] == [
        ("2026-12-11", "a"),
        ("2026-12-11", "b"),
    ]
    assert [p["chapterId"] for p in data["weakPoints"]] == ["a", "b"]
    assert all("建议回顾" in p["reason"] for p in data["weakPoints"])


@pytest.mark.parametrize(
    ("kind", "video", "chapter", "expected"),
    [
        ("practice", "known", "session", "source"),
        ("chapter_exam", None, "session", "session"),
        ("practice", None, "session", "session"),
        ("practice", "missing", "session", "session"),
        ("practice", "missing", None, None),
        ("practice", None, None, None),
    ],
)
def test_chapter_evidence_does_not_change_global_scores(
    client, db_session, fake_llm, kind, video, chapter, expected
):
    db_session.add(Video(videoId="known", chapterId="source", title="题目来源"))
    add_result(db_session, "right", correct=True)
    add_result(db_session, "wrong", chapter=chapter, video=video, session_type=kind)
    data = client.get(URL).json()["data"]
    assert data["profile"]["overallAccuracy"] == 0.5
    assert data["profile"]["subjectiveAverageScore"] == 0.5
    if expected is None:
        assert data["masteryTrend"] == data["weakPoints"] == []
        assert not fake_llm.calls
    else:
        for field in ("masteryTrend", "weakPoints"):
            assert [(row["chapterId"], row["accuracy"]) for row in data[field]] == [(expected, 0)]


@pytest.mark.parametrize(
    "source, session",
    [("", "unit"), ("   ", "unit"), ("\t", "unit"), (" ", None), (None, "  "), ("\n", "\t")],
)
def test_blank_chapters_fall_back_without_distorting_scores(client, db_session, source, session):
    db_session.add(Chapter(chapterId="unit", title="函数", courseId="course"))
    db_session.add(Video(videoId="v", chapterId=source, title="函数入门"))
    add_result(db_session, "right", correct=True)
    add_result(db_session, "wrong", chapter=session, video="v", feedback="")

    report = client.get(URL).json()["data"]
    assert report["profile"]["overallAccuracy"] == 0.5
    assert report["profile"]["subjectiveAverageScore"] == 0.5
    for field in ("masteryTrend", "weakPoints"):
        points = [(p["chapterId"], p["chapterTitle"], p["accuracy"]) for p in report[field]]
        assert points == ([("unit", "函数", 0)] if session == "unit" else [])


@pytest.mark.parametrize(
    "rates, expected",
    [
        ([(3, 5)], []),
        ([(3, 5), (1, 2), (2, 5), (1, 5), (0, 5)], [("c4", 0), ("c3", 0.2), ("c2", 0.4)]),
    ],
)
def test_weak_points_exclude_sixty_percent_and_keep_three_lowest(
    client, db_session, rates, expected
):
    for index, (correct, total) in enumerate(rates):
        for n in range(total):
            add_result(
                db_session, f"{index}-{n}", chapter=f"c{index}", correct=n < correct, feedback=""
            )
    points = client.get(URL).json()["data"]["weakPoints"]
    assert [(point["chapterId"], point["accuracy"]) for point in points] == expected
    assert all("建议回顾" in point["reason"] for point in points)


@pytest.mark.parametrize("submitted", [None, datetime(2026, 12, 9, 12)])
def test_activity_counts_later_answer_even_if_pending(client, db_session, submitted):
    add_result(db_session, "pending", status="manual")
    db_session.get(PracticeSession, "pending").submittedAt = submitted
    db_session.get(PracticeAnswer, "pending").answeredAt = datetime(2026, 12, 9, 16)
    db_session.commit()
    profile = client.get(URL).json()["data"]["profile"]
    assert profile["lastActiveAt"] == "2026-12-10T00:00:00+08:00"
    assert profile["overallAccuracy"] is None


@pytest.mark.parametrize("status", ["manual", "failed"])
def test_non_auto_scores_cannot_dilute_accuracy(client, db_session, status):
    add_result(db_session, "right", chapter="ch", correct=True)
    add_result(db_session, "stale", chapter="ch", status=status)
    db_session.get(PracticeAnswer, "stale").score = 0
    db_session.commit()
    data = client.get(URL).json()["data"]
    assert data["profile"]["overallAccuracy"] == 1
    assert data["profile"]["subjectiveAverageScore"] == 1
    assert data["masteryTrend"]
    assert all(point["accuracy"] == 1 for point in data["masteryTrend"])
    assert not data["weakPoints"]
