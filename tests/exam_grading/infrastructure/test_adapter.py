import pytest

from composition.producers import build_grading_adapter
from contexts.self_practice.domain.ports import Option, Question
from shared.infrastructure.config import Settings


@pytest.fixture
def adapter(fake_llm):
    return build_grading_adapter(llm=fake_llm, settings=Settings())


def grade(adapter, question, answer):
    return adapter.grade(practiceId="practice-1", question=question, answer=answer)


def test_selection_requires_entire_correct_set(adapter, fake_llm):
    question = Question(
        id="p-01",
        type="indefinite",
        stem="选出正确项",
        options=[Option(label=label, text=label) for label in "ABCD"],
        referenceAnswer=[0, 2],
        points=40,
    )
    result = grade(adapter, question, [2, 0])
    assert (result.questionId, result.score, result.maxScore, result.isCorrect) == (
        "p-01",
        40,
        40,
        True,
    )
    assert result.reference == "正确选项：A、C"
    assert grade(adapter, question, [0]).score == 0
    assert grade(adapter, question, [0, 1, 2]).score == 0
    assert grade(adapter, question, None).feedback == "未作答"
    assert not fake_llm.calls


def test_code_gives_partial_credit_and_preserves_literal_whitespace(adapter):
    question = Question(
        id="p-02",
        type="code",
        stem="补全",
        blanks=3,
        referenceAnswer=["len(arr)", "'a b'", "item"],
        points=10,
    )
    partial = grade(adapter, question, [" len(arr) ", "'a  b'", ""])
    assert (partial.score, partial.maxScore, partial.isCorrect) == (3.33, 10, False)
    assert grade(adapter, question, ["len(arr)", "'a b'", "item"]).score == 10


def test_essay_retries_invalid_score_then_scales_to_awarded_points(adapter, fake_llm):
    question = Question(
        id="p-03",
        type="essay",
        stem="解释概念",
        referenceAnswer="定義与示例",
        points=8,
    )
    fake_llm.set_responses(
        [
            '{"score": 150, "feedback": "越界"}',
            '{"score": 60, "feedback": "定义正确，可补例子"}',
        ]
    )
    result = grade(adapter, question, "这是我的定义")
    assert (result.score, result.maxScore, result.isCorrect) == (4.8, 8, True)
    assert result.feedback == "定义正确，可补例子"
    assert len(fake_llm.calls) == 2


def test_scenario_failure_is_ungraded_but_blank_is_zero(adapter, fake_llm):
    question = Question(
        id="p-04",
        type="scenario",
        stem="怎样处理？",
        scenario="团队任务",
        referenceAnswer="说明约束和分析过程",
        points=10,
    )
    blank = grade(adapter, question, "  ")
    assert (blank.score, blank.isCorrect, blank.needsManualReview) == (0, False, False)
    assert not fake_llm.calls

    def timeout(*args, **kwargs):
        raise TimeoutError

    fake_llm.responder = timeout
    pending = grade(adapter, question, "我的处理方案")
    assert (pending.score, pending.isCorrect, pending.needsManualReview) == (None, False, True)
    assert pending.maxScore == 10
    assert "待复核" in pending.feedback


@pytest.mark.parametrize("points", [0, -1, float("inf"), float("nan")])
def test_missing_or_invalid_points_are_contract_errors(adapter, fake_llm, points):
    question = Question(
        id="p-05",
        type="essay",
        stem="解释概念",
        referenceAnswer="定义",
        points=points,
    )
    with pytest.raises(ValueError, match="分值"):
        grade(adapter, question, "我的答案")
    assert not fake_llm.calls
