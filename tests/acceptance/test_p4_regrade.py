"""P4 补评：成功路径、拒绝路径与幂等。"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from scripts.regrade import RegradeError, regrade
from shared.infrastructure.db.base import utcnow
from shared.infrastructure.db.models import (
    PracticeAnswer,
    PracticeQuestion,
    PracticeReview,
    PracticeSession,
)

PRACTICE = "pr-review"
QUESTION = "pr-review-q1"
STUDENT = "student-review"


def _seed(
    db: Session,
    *,
    status: str = "submitted",
    grading_status: str = "manual",
    score: float | None = None,
    points: float = 100.0,
) -> None:
    db.add(
        PracticeSession(
            practiceId=PRACTICE,
            studentId=STUDENT,
            courseId="course-1",
            courseTitle="验收课程",
            chapterId=None,
            videoIds=[],
            sessionType="practice",
            status=status,
            startedAt=utcnow(),
            submittedAt=utcnow() if status == "submitted" else None,
            submitStartedAt=None,
            totalScore=0.0,
            fullScore=points,
            correctCount=0,
            questionCount=1,
        )
    )
    db.add(
        PracticeQuestion(
            questionId=QUESTION,
            practiceId=PRACTICE,
            videoId=None,
            questionType="essay",
            content={"stem": "【待评样本】请说明"},
            referenceAnswer=["要点一"],
            explanation="",
            points=points,
            status="active",
        )
    )
    db.add(
        PracticeAnswer(
            answerId="ans-review",
            practiceId=PRACTICE,
            questionId=QUESTION,
            studentId=STUDENT,
            answerContent="我的作答",
            isCorrect=False,
            score=score,
            maxScore=points,
            feedback="本题自动批改未完成",
            gradingStatus=grading_status,
            answeredAt=utcnow(),
        )
    )
    db.commit()


def _regrade(db: Session, **overrides):
    payload = {
        "practice_id": PRACTICE,
        "question_id": QUESTION,
        "score": 80.0,
        "reviewer": "shiqi",
        "reason": "人工核对参考答案后补分",
        "host_user": "host-a",
        "operation_id": "op-1",
    }
    payload.update(overrides)
    return regrade(db, **payload)


def test_regrade_writes_score_totals_and_audit(db_session: Session):
    _seed(db_session)

    result = _regrade(db_session)

    assert result["status"] == "regraded"
    assert result["totalScore"] == 80.0
    assert result["correctCount"] == 1

    db_session.expire_all()
    answer = db_session.get(PracticeAnswer, "ans-review")
    assert answer is not None
    assert answer.score == 80.0
    assert answer.isCorrect is True
    assert answer.gradingStatus == "auto"

    session_row = db_session.get(PracticeSession, PRACTICE)
    assert session_row.totalScore == 80.0
    assert session_row.correctCount == 1

    review = db_session.scalar(select(PracticeReview))
    assert review is not None
    assert review.reviewer == "shiqi"
    assert review.hostUser == "host-a"
    assert review.scoreBefore is None
    assert review.scoreAfter == 80.0
    assert review.statusBefore == "manual"
    assert review.statusAfter == "auto"
    assert review.reason


def test_regrade_zero_keeps_incorrect(db_session: Session):
    _seed(db_session)
    _regrade(db_session, score=0.0)

    db_session.expire_all()
    answer = db_session.get(PracticeAnswer, "ans-review")
    assert answer.score == 0.0
    assert answer.isCorrect is False
    assert db_session.get(PracticeSession, PRACTICE).correctCount == 0


@pytest.mark.parametrize("score", [-1, 101])
def test_regrade_rejects_out_of_range(db_session: Session, score: float):
    _seed(db_session)
    with pytest.raises(RegradeError):
        _regrade(db_session, score=score)


def test_regrade_rejects_already_scored(db_session: Session):
    _seed(db_session, grading_status="auto", score=60.0)
    with pytest.raises(RegradeError):
        _regrade(db_session)


def test_regrade_rejects_unsubmitted_practice(db_session: Session):
    _seed(db_session, status="in_progress")
    with pytest.raises(RegradeError):
        _regrade(db_session)


def test_regrade_is_idempotent_by_operation_id(db_session: Session):
    _seed(db_session)
    first = _regrade(db_session, operation_id="op-dup", score=80.0)
    second = _regrade(db_session, operation_id="op-dup", score=90.0)

    assert first["status"] == "regraded"
    assert second["status"] == "duplicate"
    assert second["score"] == 80.0

    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(PracticeReview)) == 1
    assert db_session.get(PracticeAnswer, "ans-review").score == 80.0


def test_regrade_requires_reviewer_and_reason(db_session: Session):
    _seed(db_session)
    with pytest.raises(RegradeError):
        _regrade(db_session, reviewer="")
    with pytest.raises(RegradeError):
        _regrade(db_session, reason="  ")


def test_regrade_rejects_operation_id_reused_for_other_target(db_session: Session):
    _seed(db_session)
    _regrade(db_session, operation_id="op-shared")

    with pytest.raises(RegradeError):
        _regrade(db_session, operation_id="op-shared", question_id="another-question")


def test_host_user_defaults_to_execution_environment(db_session: Session, monkeypatch):
    """不传 host_user 时记录执行环境账号，而不是空值。"""
    _seed(db_session)
    monkeypatch.setattr("scripts.regrade.getpass.getuser", lambda: "env-account")

    payload = {
        "practice_id": PRACTICE,
        "question_id": QUESTION,
        "score": 80.0,
        "reviewer": "shiqi",
        "reason": "人工补分",
        "operation_id": "op-env",
    }
    regrade(db_session, **payload)

    db_session.expire_all()
    review = db_session.scalar(select(PracticeReview))
    assert review.hostUser == "env-account"
