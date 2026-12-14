import json
from pathlib import Path

import pytest

from composition.producers import build_grading_adapter
from contracts.practice import Option, Question
from contracts.question_snapshot import derive_rubric
from shared.common.exception import BadRequestError, InternalError, LLMUnavailableError
from shared.infrastructure.config import Settings


@pytest.fixture
def adapter(fake_llm):
    return build_grading_adapter(llm=fake_llm, settings=Settings())


def grade(adapter, question, answer):
    return adapter.grade(practiceId="practice-1", question=question, answer=answer)


def test_rubric_applies_pass_threshold_before_rounding_display_score(adapter, fake_llm):
    reference = ["一", "二", "三", "四", "五"]
    question = Question(
        id="essay", type="essay", stem="给出五个要点", points=2.22,
        referenceAnswer=reference, gradingRubric=derive_rubric(reference),
    )
    fake_llm.set_responses([json.dumps({
        "verdicts": [
            {"id": f"p{index}", "satisfied": index <= 3, "evidence": point if index <= 3 else None}
            for index, point in enumerate(reference, 1)
        ],
    })])
    result = grade(adapter, question, "一、二、三")
    assert result.score == 1.33
    assert result.isCorrect


@pytest.mark.parametrize(
    "case",
    json.loads(Path(__file__).with_name("rubric-predicate-cases.json").read_text(encoding="utf-8")),
    ids=lambda case: case["id"],
)
def test_rubric_scores_the_two_report_operations_independently(adapter, fake_llm, case):
    reference = ["日报按门店和日期分别统计。", "重跑覆盖对应的日报结果。"]
    rubric = derive_rubric(reference)
    question = Question(
        id="report", type="scenario", stem="说明日报聚合和重跑写入方式。", points=20,
        referenceAnswer=reference, gradingRubric=rubric,
    )
    quotes = [case["aggregationEvidence"], case["overwriteEvidence"]]
    fake_llm.set_responses([json.dumps({
        "verdicts": [
            {"id": item.id, "satisfied": quote is not None, "evidence": quote}
            for item, quote in zip(rubric.items, quotes, strict=True)
        ],
    })])

    result = grade(adapter, question, case["answer"])

    assert result.score == 10 * sum(quote is not None for quote in quotes)
    assert result.rubricResult["outcome"] == "scored"
    assert [item["quote"] for item in result.rubricResult["items"]] == quotes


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


def test_code_gives_partial_credit_and_preserves_literal_whitespace(adapter, fake_llm):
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
    assert not fake_llm.calls


@pytest.mark.parametrize("error", [ConnectionError, LLMUnavailableError])
def test_unavailable_model_keeps_subjective_score_pending(adapter, fake_llm, error):
    def unavailable(*args, **kwargs):
        raise error("模拟模型不可用")

    fake_llm.responder = unavailable
    question = Question(id="essay", type="essay", stem="说明理由", referenceAnswer="要点", points=10)
    result = grade(adapter, question, "我的理由")
    assert fake_llm.calls
    assert (result.questionId, result.maxScore) == ("essay", 10)
    assert (result.score, result.isCorrect, result.needsManualReview) == (None, False, True)


@pytest.mark.parametrize(
    ("reference", "answer", "correct"),
    [
        ("len(arr)", "len（arr）", True),
        ("len(arr)", "len(arr);", True),
        ("len(arr);", "len（arr）", True),
        ("len(arr)；", "len(arr)", True),
        ("len(arr);;", "len(arr)", False),
        ("x = 1;", "x = 1", False),
        ("x # comment;", "x # comment", False),
        ("print('x');", "print('x')", False),
        ("len(arr)", "len(arr);;", False),
        ("x = 1", "x = 1;", False),
        ("x,", "x", False),
        ("items[1]", "items[①]", False),
        ("'a b'", "'a  b'", False),
        ("print('（x）')", "print('(x)')", False),
        ("len(arr)", "len (arr)", False),
    ],
)
def test_code_format_compatibility_preserves_meaning(adapter, reference, answer, correct):
    question = Question(
        id="code-01",
        type="code",
        stem="补全",
        blanks=1,
        referenceAnswer=[reference],
        points=10,
    )
    result = grade(adapter, question, [answer])
    assert (result.isCorrect, result.score) == (correct, 10 if correct else 0)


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


def test_subjective_reference_list_keeps_every_point(adapter, fake_llm):
    last_point = "其他方案的合理取舍" * 60
    question = Question(
        id="list-01",
        type="scenario",
        stem="说明方案",
        referenceAnswer=["  分析约束  ", last_point],
        points=8,
    )
    fake_llm.set_responses(['{"score": 75, "feedback": "约束分析合理"}'])
    result = grade(adapter, question, "我的方案")
    expected = f"1. 分析约束\n2. {last_point}"
    assert result.score == 6
    assert result.reference == expected
    assert json.loads(fake_llm.calls[0]["prompt"])["参考要点"] == expected


@pytest.mark.parametrize("reference", [[], ["要点", 10], ["要点", " "], " "])
def test_malformed_subjective_reference_is_a_snapshot_error(adapter, fake_llm, reference):
    question = Question(
        id="bad-reference",
        type="essay",
        stem="说明概念",
        referenceAnswer=reference,
        points=8,
    )
    with pytest.raises(InternalError):
        grade(adapter, question, "我的答案")
    assert not fake_llm.calls


def test_invalid_answer_is_a_bad_request(adapter, fake_llm):
    choice = Question(
        id="wrong-choice",
        type="indefinite",
        stem="请选择",
        options=[Option(label=label, text=label) for label in "ABCD"],
        referenceAnswer=[0],
        points=10,
    )
    code = Question(
        id="wrong-blanks",
        type="code",
        stem="补全",
        blanks=2,
        referenceAnswer=["x", "y"],
        points=10,
    )
    essay = Question(
        id="wrong-essay",
        type="essay",
        stem="说明概念",
        referenceAnswer="参考要点",
        points=10,
    )
    for question, answer in [(choice, [4]), (code, ["x"]), (essay, ["作答"])]:
        with pytest.raises(BadRequestError) as error:
            grade(adapter, question, answer)
        assert error.value.http_status == 400
    assert not fake_llm.calls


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
    assert "自动批改未完成" in pending.feedback


@pytest.mark.parametrize("points", [0, -1, float("inf"), float("nan")])
def test_missing_or_invalid_points_are_contract_errors(app, adapter, fake_llm, caplog, points):
    question = Question(
        id="p-05",
        type="essay",
        stem="解释概念",
        referenceAnswer="定义",
        points=points,
    )
    with pytest.raises(InternalError) as error:
        grade(adapter, question, "我的答案")
    assert error.value.http_status == 500
    event = json.loads(caplog.records[-1].getMessage())
    assert event["practiceId"] == "practice-1"
    assert event["questionId"] == "p-05"
    assert event["field"] == "points"
    assert not fake_llm.calls


@pytest.mark.parametrize(
    ("kind", "reference", "blanks"),
    [("indefinite", [True], 0), ("code", [], 0), ("code", ["x"], 2), ("code", [" "], 1)],
)
def test_invalid_snapshot_precedes_blank_answer(adapter, kind, reference, blanks):
    question = Question(
        id="bad",
        type=kind,
        stem="题目",
        points=10,
        options=[Option(label="A", text="a"), Option(label="B", text="b")],
        referenceAnswer=reference,
        blanks=blanks,
    )
    with pytest.raises(InternalError):
        grade(adapter, question, None)


def test_blank_code_is_zero(adapter):
    question = Question(
        id="blank", type="code", stem="填空", points=10, referenceAnswer=["x"], blanks=1
    )
    assert grade(adapter, question, []).score == 0
