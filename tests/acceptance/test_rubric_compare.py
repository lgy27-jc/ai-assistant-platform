"""逐项对照脚本的单测：覆盖一多一少抵消、全错样本与 140 项口径。"""

from __future__ import annotations

from scripts.acceptance.rubric_semantic_compare import (
    build_report,
    compare_sample,
    summarize,
)

ALL_ITEMS = [f"p{index}" for index in range(1, 11)]


def _sample(sample_id: str, *, expected: int, score: float, satisfied: list[str], outcome="scored"):
    return {
        "id": sample_id,
        "expected": expected,
        "answer": "作答",
        "grade": {"score": score, "referenceAnswer": ["要点"]},
        "audit": {
            "outcome": outcome,
            "items": [
                {"id": item, "satisfied": item in satisfied} for item in ALL_ITEMS
            ],
        },
    }


def _expected(sample_id: str, score: int, items: list[str]):
    return {"expectedScore": score, "expectedItems": items}


def test_compare_marks_extra_and_missing_separately():
    sample = _sample("s1", expected=80, score=90.0, satisfied=[*ALL_ITEMS[:9]])
    row = compare_sample(sample, _expected("s1", 80, ALL_ITEMS[:8]), ALL_ITEMS)

    assert row["extra"] == ["p9"]
    assert row["missing"] == []
    assert row["itemsOk"] is False
    assert row["verdictsMatched"] == 9


def test_extra_and_missing_do_not_cancel_out():
    """一多一少抵消时，逐项仍必须判失败。"""
    satisfied = ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p10"]  # 少了 p9，多了 p10
    sample = _sample("s2", expected=80, score=80.0, satisfied=satisfied)
    expected = _expected("s2", 80, ["p1", "p2", "p3", "p4", "p5", "p6", "p7", "p8", "p9"])

    row = compare_sample(sample, expected, ALL_ITEMS)
    assert row["scoreOk"] is True
    assert row["itemsOk"] is False
    assert row["verdictsMatched"] == 8


def test_zero_samples_count_ten_unsatisfied_verdicts():
    sample = _sample("s0", expected=0, score=0.0, satisfied=[])
    row = compare_sample(sample, _expected("s0", 0, []), ALL_ITEMS)

    assert row["itemsOk"] is True
    assert row["verdictsMatched"] == 10
    assert row["verdictsTotal"] == 10


def test_report_passes_only_when_scores_and_verdicts_are_both_perfect():
    perfect = build_report(
        [
            _sample("a", expected=100, score=100.0, satisfied=ALL_ITEMS),
            _sample("b", expected=0, score=0.0, satisfied=[]),
        ],
        {
            "items": ALL_ITEMS,
            "samples": {"a": _expected("a", 100, ALL_ITEMS), "b": _expected("b", 0, [])},
        },
    )
    assert perfect["summary"]["passed"] is True
    assert perfect["summary"]["verdictsMatched"] == perfect["summary"]["verdictsTotal"] == 20

    one_extra = build_report(
        [_sample("a", expected=90, score=100.0, satisfied=ALL_ITEMS)],
        {"items": ALL_ITEMS, "samples": {"a": _expected("a", 90, ALL_ITEMS[:9])}},
    )
    assert one_extra["summary"]["passed"] is False


def test_summarize_counts_verdicts_not_expected_items():
    rows = [
        {"scoreOk": True, "itemsOk": True, "verdictsMatched": 10, "verdictsTotal": 10},
        {"scoreOk": False, "itemsOk": False, "verdictsMatched": 9, "verdictsTotal": 10},
    ]
    summary = summarize(rows)
    assert summary["samples"] == 2
    assert summary["verdictsMatched"] == 19
    assert summary["verdictsTotal"] == 20
    assert summary["itemsAllOk"] is False


def test_single_sample_file_cannot_pass():
    """只交一条样本不能绕过 14/14。"""
    report = build_report(
        [_sample("a", expected=100, score=100.0, satisfied=ALL_ITEMS)],
        {
            "items": ALL_ITEMS,
            "samples": {
                "a": _expected("a", 100, ALL_ITEMS),
                "b": _expected("b", 0, []),
            },
        },
    )
    assert report["summary"]["passed"] is False
    assert report["summary"]["errors"]


def test_missing_verdict_records_are_not_counted_as_unsatisfied():
    """audit.items 为空时不能把「没报」当成「判了未满足」。"""
    sample = _sample("s0", expected=0, score=0.0, satisfied=[])
    sample["audit"]["items"] = []

    row = compare_sample(sample, _expected("s0", 0, []), ALL_ITEMS)
    assert row["coveredAllItems"] is False
    assert row["verdictsMatched"] == 0
    assert row["itemsOk"] is False
