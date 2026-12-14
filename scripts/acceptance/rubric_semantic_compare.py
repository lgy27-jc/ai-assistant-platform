"""逐项语义对照：把冻结样本的预期命中项与模型逐项裁决对齐。

验收口径（2026-12-13 决策 Q7）：
- 总分 14/14 且逐项裁决 140/140 才算通过；
- 一多一少相互抵消仍记逐项失败；
- 期望集合来自 `acceptance/20261213-implement/expected-sets.json`（已逐条核对作答文本）。

用法（项目根目录）：

    python -m scripts.acceptance.rubric_semantic_compare \
        --results D:/new-assistant/acceptance/implement-20261213-144447/results.json \
        --expected acceptance/20261213-implement/expected-sets.json \
        --out D:/new-assistant/_tmp/rubric-items-report.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


def load_results(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("results") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError(f"无法从 {path} 读取 results 列表")
    return rows


def load_expected(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    samples = payload.get("samples") or []
    items = payload.get("items") or []
    if not samples or not items:
        raise ValueError(f"{path} 缺少 samples 或 items")
    return {"items": list(items), "samples": {item["id"]: item for item in samples}}


def _digest(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def compare_sample(
    sample: dict[str, Any],
    expected: dict[str, Any],
    all_items: list[str],
) -> dict[str, Any]:
    """单条样本：10 项裁决逐项对齐，并给出可复核摘要。"""
    audit = sample.get("audit") or {}
    actual_rows = audit.get("items") or []
    actual = {row["id"] for row in actual_rows if row.get("satisfied")}
    reported = {row["id"] for row in actual_rows}
    universe = set(all_items)
    wanted = set(expected.get("expectedItems") or [])
    expected_score = expected.get("expectedScore", sample.get("expected"))
    score = (sample.get("grade") or {}).get("score")

    covered = reported == universe
    matched = len(actual & wanted) + len((universe - actual) & (universe - wanted))
    return {
        "id": sample.get("id"),
        "expectedScore": expected_score,
        "actualScore": score,
        "scoreOk": score == expected_score,
        "expectedItems": sorted(wanted),
        "actualItems": sorted(actual),
        "missing": sorted(wanted - actual),
        "extra": sorted(actual - wanted),
        "coveredAllItems": covered,
        # 缺少裁决记录时不能把「没报」当成「判了未满足」。
        "verdictsMatched": matched if covered else 0,
        "verdictsTotal": len(universe),
        "itemsOk": covered and matched == len(universe),
        "outcome": audit.get("outcome"),
        "digests": {
            "answer": _digest(sample.get("answer")),
            "reference": _digest((sample.get("grade") or {}).get("referenceAnswer")),
            "expectedItems": _digest(sorted(wanted)),
        },
    }


def summarize(samples: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "samples": len(samples),
        "scoresMatched": sum(1 for sample in samples if sample["scoreOk"]),
        "verdictsMatched": sum(sample["verdictsMatched"] for sample in samples),
        "verdictsTotal": sum(sample["verdictsTotal"] for sample in samples),
        "itemsAllOk": all(sample["itemsOk"] for sample in samples),
        "scoresAllOk": all(sample["scoreOk"] for sample in samples),
    }


def build_report(results: list[dict[str, Any]], expected: dict[str, Any]) -> dict[str, Any]:
    all_items = expected["items"]
    known = expected["samples"]
    seen = [sample.get("id") for sample in results if sample.get("id") in known]
    errors: list[str] = []
    missing = sorted(set(known) - set(seen))
    duplicated = sorted({sample_id for sample_id in seen if seen.count(sample_id) > 1})
    if missing:
        errors.append(f"缺少样本：{missing}")
    if duplicated:
        errors.append(f"样本重复：{duplicated}")
    if len(seen) != len(known):
        errors.append(f"样本数不符：{len(seen)} != {len(known)}")

    compared = [
        compare_sample(sample, known[sample["id"]], all_items)
        for sample in results
        if sample.get("id") in known
    ]
    summary = summarize(compared)
    summary["errors"] = errors
    summary["passed"] = summary["scoresAllOk"] and summary["itemsAllOk"] and not errors
    return {"summary": summary, "samples": compared}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="逐项语义对照（冻结 14 条样本）")
    parser.add_argument("--results", required=True, type=Path)
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)

    report = build_report(load_results(args.results), load_expected(args.expected))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    summary = report["summary"]
    print(
        f"scores {summary['scoresMatched']}/{summary['samples']}  "
        f"verdicts {summary['verdictsMatched']}/{summary['verdictsTotal']}  "
        f"passed={summary['passed']}"
    )
    for sample in report["samples"]:
        if not sample["itemsOk"] or not sample["scoreOk"]:
            print(
                f"  {sample['id']}: score {sample['actualScore']} (期望 {sample['expectedScore']}) "
                f"缺 {sample['missing']} 多 {sample['extra']}"
            )
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
