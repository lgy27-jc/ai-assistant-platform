"""练习域纯函数测试：配额、作答归一、分值、参考答案文本。"""

from __future__ import annotations

import pytest

from contexts.self_practice.domain.aggregation import summarize_grades
from contexts.self_practice.domain.answers import (
    empty_answer,
    is_blank_answer,
    normalize_answer,
)
from contexts.self_practice.domain.points import assign_points, total_points
from contexts.self_practice.domain.ports import (
    GradeResult,
    Option,
    Question,
    QuestionType,
)
from contexts.self_practice.domain.question_view import reference_text
from contexts.self_practice.domain.quota import ensure_daily_quota
from shared.common.exception import BadRequestError, QuotaExceededError


def test_quota_blocks_when_limit_reached():
    ensure_daily_quota(used=0, limit=2, session_type="practice")
    ensure_daily_quota(used=1, limit=2, session_type="practice")
    with pytest.raises(QuotaExceededError) as exc:
        ensure_daily_quota(used=2, limit=2, session_type="practice")
    assert "2/2" in str(exc.value)


def test_chapter_exam_quota_message():
    with pytest.raises(QuotaExceededError) as exc:
        ensure_daily_quota(used=1, limit=1, session_type="chapter_exam")
    assert "章节考试" in str(exc.value)


def test_normalize_indefinite_sorts_and_dedupes():
    assert normalize_answer(QuestionType.INDEFINITE, [2, 0, 2], option_count=4) == [0, 2]
    assert normalize_answer(QuestionType.INDEFINITE, None, option_count=4) == []


@pytest.mark.parametrize("raw", [[4], [-1], ["A"], [True]])
def test_normalize_indefinite_rejects_invalid(raw):
    with pytest.raises(BadRequestError):
        normalize_answer(QuestionType.INDEFINITE, raw, option_count=4)


def test_normalize_code_pads_and_rejects_overflow():
    assert normalize_answer(QuestionType.CODE, ["x"], blanks=2) == ["x", ""]
    assert normalize_answer(QuestionType.CODE, None, blanks=2) == ["", ""]
    with pytest.raises(BadRequestError):
        normalize_answer(QuestionType.CODE, ["a", "b", "c"], blanks=2)


def test_blank_answer_detection_and_empty_answer():
    assert empty_answer(QuestionType.CODE, blanks=2) == ["", ""]
    assert is_blank_answer(QuestionType.ESSAY, "   ")
    assert not is_blank_answer(QuestionType.ESSAY, "作答")
    assert is_blank_answer(QuestionType.CODE, ["", " "])
    assert not is_blank_answer(QuestionType.INDEFINITE, [0])


def _question(question_type: QuestionType, **kwargs) -> Question:
    return Question(id="q1", type=question_type, stem="题干", **kwargs)


def test_assign_points_keeps_total_100_with_and_without_code():
    questions = [
        _question(QuestionType.INDEFINITE, options=[Option(label="A", text="a")]),
        _question(QuestionType.ESSAY),
        _question(QuestionType.CODE, code="x = 1", blanks=1),
        _question(QuestionType.SCENARIO),
    ]
    assign_points(questions, total=100.0)
    assert total_points(questions) == pytest.approx(100.0)
    assert [q.points for q in questions] == [40.0, 40.0, 10.0, 10.0]

    no_code = questions[:2] + questions[3:]
    assign_points(no_code, total=100.0)
    assert total_points(no_code) == pytest.approx(100.0)


def test_reference_text_for_each_type():
    indefinite = _question(
        QuestionType.INDEFINITE,
        options=[Option(label="A", text="a"), Option(label="B", text="b"), Option(label="C", text="c")],
        referenceAnswer=[0, 2],
    )
    assert reference_text(indefinite) == "A、C"

    code = _question(QuestionType.CODE, referenceAnswer=["len(arr)", "-1"])
    assert reference_text(code) == "第1空：len(arr)；第2空：-1"

    essay = _question(QuestionType.ESSAY, referenceAnswer=["要点一", "要点二"])
    assert reference_text(essay) == "要点一；要点二"


def test_summarize_grades_treats_manual_as_zero():
    results = [
        GradeResult(questionId="q1", isCorrect=True, score=40.0, maxScore=40.0),
        GradeResult(
            questionId="q2",
            isCorrect=False,
            score=None,
            maxScore=60.0,
            needsManualReview=True,
        ),
    ]
    total, full, correct = summarize_grades(results)
    assert total == 40.0
    assert full == 100.0
    assert correct == 1
