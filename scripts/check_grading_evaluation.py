"""Check a frozen rubric regression or the independently reviewed grading gate."""

import argparse
import json
from collections import Counter
from pathlib import Path

REGRESSION_IDS = {
    f"{kind}-{score}"
    for kind in ("essay", "scenario")
    for score in (0, 50, 60, 70, 80, 90, 100)
}


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def model_ids(report: dict) -> set[str | None]:
    return {
        call.get("response_model")
        for call in report["calls"]
        if call.get("phase") == "grade" and call.get("error") is None
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--independent", action="store_true")
    args = parser.parse_args()
    report = load(args.report)
    rows = report["results"]
    ids = [row["id"] for row in rows]
    models = model_ids(report)
    comparable = len(models) == 1 and None not in models and models == model_ids(load(args.baseline))
    if len(ids) != len(set(ids)):
        parser.error("评测样本 ID 重复")
    if args.independent:
        reviewer = report.get("reviewer")
        if not isinstance(reviewer, str) or not reviewer.strip() or Counter(
            row["kind"] for row in rows
        ) != {"essay": 20, "scenario": 20}:
            parser.error("独立验收需要评审人和论述、场景各 20 条")
    elif set(ids) != REGRESSION_IDS:
        parser.error("需要完整的 14 条固定分档样本")

    exact = pending = over = under = crosses_threshold = invalid_evidence = 0
    max_over = 0.0
    for row in rows:
        expected = row["expected"]
        grade = row["grade"]
        score = grade["score"]
        if score is None:
            pending += 1
            continue
        exact += score == expected
        over += score > expected
        under += score < expected
        max_over = max(max_over, score - expected)
        crosses_threshold += bool(grade["isCorrect"]) != (expected >= 60)
        invalid_evidence += row.get("evidence_error") is True

    passed = exact == len(rows)
    if args.independent:
        if any(type(row.get("evidence_error")) is not bool for row in rows):
            parser.error("每条独立验收记录需要评审人填写 evidence_error")
        passed = exact >= 38 and pending <= 1 and over <= 1 and max_over <= 10 and under == 0
    passed = passed and comparable and not crosses_threshold and not invalid_evidence
    print(json.dumps({
        "passed": passed, "comparable": comparable, "total": len(rows), "exact": exact,
        "pending": pending, "over": over, "under": under, "maxOver": max_over,
        "crossesThreshold": crosses_threshold, "invalidEvidence": invalid_evidence,
        "differentScores": [row["id"] for row in rows if row["expected"] != row["grade"]["score"]],
    }, ensure_ascii=False))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
