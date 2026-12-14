"""评分质量复测：scenario-90（整数分）与 scenario-80（门店/日期聚合）。

只做两条对照，不重跑整套 14 条；用真实 DeepSeek、逐项评分试运行（dev + SQLite 内存库），
走产品真实的「出题快照 → 交卷 → 逐项裁决」链路，并留存模型、总分与逐项裁决。

    python acceptance/20261214-rubric-retest/run_retest.py \
        --out D:/new-assistant/_pt_a1/rubric_retest.json

证据口径：
- 预期命中集合 = 10 项去掉 `omitted`（来自冻结样本）；
- 实际命中集合 = 数据库 `practice_answer.rubric_result.items[].satisfied`；
- 总分与逐项分别判定，报告模型请求名/响应名、traceId、每次调用的 prompt 摘要。
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

FROZEN = REPO_ROOT.parent / "acceptance" / "20261212-rubric-pilot"
CASES = ("scenario-90", "scenario-80")
ALL_ITEMS = [f"p{index}" for index in range(1, 11)]
RULE = (
    "评分规则：下列编号的十项每项恰好 10 分。该项事实或规则完整正确给 10 分，"
    "漏答或错误给 0 分。术语和顺序等价即可。不得给额外分，每项独立核对，"
    "不要仅凭叙述流畅程度给分。"
)
SCENARIO = {
    "stem": "请根据业务约定写出订单日报处理流程。以下十项各自独立判分，顺序不限。",
    "scenario": (
        "业务约定：缺订单号的原始行直接丢弃。订单身份由门店号和订单号共同决定。"
        "同一身份保留事件时间最新的记录，事件时间相同时以入库序号大的为准。"
        "先完成去重，再保留已付款交易，全额退款不计入金额。"
        "日期依据最终记录的事件时间按北京时间切分。金额以整数分计算。"
        "日报按门店和日期分别统计，重跑覆盖对应的日报结果。"
    ),
    "criteria": [
        "处理缺订单号的行", "订单身份或去重键", "选择同一订单的哪条记录", "事件时间相同的决胜规则",
        "筛选已付款交易的时点和条件", "全额退款怎么处理", "分日所用的时间字段与时区",
        "金额的计算单位和类型", "日报聚合维度", "重跑时如何写入结果",
    ],
}


def configure() -> None:
    from dotenv import dotenv_values

    config = dotenv_values(REPO_ROOT / ".env")
    key = str(config.get("DEEPSEEK_API_KEY") or "").strip()
    base = config.get("DEEPSEEK_API_BASE") or "https://api.deepseek.com"
    parsed = urlsplit(base)
    if not key or parsed.scheme != "https" or parsed.netloc != "api.deepseek.com":
        raise SystemExit("未配置官方 DeepSeek 凭据或端点，无法做真实评分复测")
    os.environ.update(
        DEEPSEEK_API_KEY=key,
        DEEPSEEK_API_BASE=base,
        LLM_PROVIDER="deepseek",
        LLM_MODEL=config.get("LLM_MODEL") or "deepseek-chat",
        LLM_TIMEOUT="60",
        LLM_MAX_RETRIES="0",
        DATABASE_URL="sqlite://",
        ENVIRONMENT="dev",
        EMBEDDING_PROVIDER="fake",
        DEBUG="false",
        GRADING_RUBRIC_PILOT="true",
    )


def question_text() -> str:
    criteria = "\n".join(f"{index}. {text}" for index, text in enumerate(SCENARIO["criteria"], 1))
    return f"{SCENARIO['stem']}\n{RULE}\n{criteria}"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="评分质量复测（scenario-90 / scenario-80）")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--sha", default=None, help="被测提交号，写入证据")
    args = parser.parse_args(argv)

    configure()

    from unittest.mock import patch

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from api.main import create_app
    from composition.dependencies import question_adapter_dep
    from contexts.self_practice.interface.dependencies import get_course_client
    from contracts.practice import Question, QuestionType
    from shared.common.util.json_util import extract_json
    from shared.infrastructure.config import get_settings
    from shared.infrastructure.db.models import PracticeAnswer
    from shared.infrastructure.db.session import session_scope
    from shared.infrastructure.llm.deepseek import DeepSeekAdapter

    frozen = json.loads((FROZEN / "frozen-student-answers.json").read_text(encoding="utf-8"))
    references = json.loads(
        (FROZEN / "generated-references.json").read_text(encoding="utf-8")
    )["scenario"]
    samples = [case for case in frozen["cases"] if case["id"] in CASES]
    if len(samples) != len(CASES):
        raise SystemExit("冻结样本缺少 scenario-90 / scenario-80")

    text = question_text()

    class FixedQuestions:
        def generate_by_video(self, *, studentId, courseDocument, videos):
            return [
                Question(
                    id="scenario",
                    type=QuestionType.SCENARIO,
                    stem=text,
                    scenario=SCENARIO["scenario"],
                    referenceAnswer=references,
                )
            ]

    calls: list[dict[str, Any]] = []
    live_chat = DeepSeekAdapter.chat
    state = {"case": ""}

    def observe(adapter, prompt, **kwargs):
        result = live_chat(adapter, prompt, **kwargs)
        calls.append(
            {
                "case": state["case"],
                "promptSha256": digest(prompt),
                "promptChars": len(prompt),
                "responseId": getattr(result.raw, "id", None),
                "responseModel": getattr(result.raw, "model", None),
                "tokens": result.total_tokens,
                "output": extract_json(result.content) or result.content,
            }
        )
        return result

    app = create_app()
    app.dependency_overrides.update(
        {question_adapter_dep: FixedQuestions, get_course_client: lambda: None}
    )

    results: list[dict[str, Any]] = []
    with patch.object(DeepSeekAdapter, "chat", observe), TestClient(app) as client:
        for sample in samples:
            state["case"] = sample["id"]
            student_id = f"retest-{sample['id']}"
            paper_response = client.post(
                "/api/v1/practice/generate",
                json={
                    "studentId": student_id,
                    "courseDocument": "合成测试课件",
                    "videos": [{"videoId": "scenario"}],
                },
            )
            paper_payload = paper_response.json()
            if paper_response.status_code != 200 or paper_payload.get("code") != 0:
                raise SystemExit(
                    f"出题失败 {paper_response.status_code}: {paper_response.text}"
                )
            paper = paper_payload["data"]
            question = paper["questions"][0]
            grade_response = client.post(
                "/api/v1/practice/grade",
                json={
                    "studentId": student_id,
                    "practiceId": paper["practiceId"],
                    "answers": [{"questionId": question["id"], "answer": sample["answer"]}],
                },
            )
            payload = grade_response.json()
            if grade_response.status_code != 200:
                raise SystemExit(f"交卷失败 {grade_response.status_code}: {grade_response.text}")
            [grade] = payload["data"]["results"]

            with session_scope() as db:
                stored = db.scalars(
                    select(PracticeAnswer).where(
                        PracticeAnswer.practiceId == paper["practiceId"]
                    )
                ).one()
                audit = stored.rubricResult
                stored_status = stored.gradingStatus

            expected_items = set(ALL_ITEMS) - {f"p{index}" for index in sample["omitted"]}
            actual_items = {
                item["id"] for item in audit["items"] if item.get("satisfied")
            }
            results.append(
                {
                    "id": sample["id"],
                    "kind": sample["kind"],
                    "expectedScore": sample["expected"],
                    "actualScore": grade["score"],
                    "scoreOk": grade["score"] == sample["expected"],
                    "expectedItems": sorted(expected_items),
                    "actualItems": sorted(actual_items),
                    "missing": sorted(expected_items - actual_items),
                    "extra": sorted(actual_items - expected_items),
                    "verdictsMatched": len(expected_items & actual_items)
                    + len((set(ALL_ITEMS) - expected_items) & (set(ALL_ITEMS) - actual_items)),
                    "itemsOk": expected_items == actual_items,
                    "feedback": grade["feedback"],
                    "needsManualReview": grade["needsManualReview"],
                    "storedStatus": stored_status,
                    "traceId": grade_response.headers.get("x-trace-id")
                    or payload.get("traceId"),
                    "audit": {
                        "version": audit.get("version"),
                        "outcome": audit.get("outcome"),
                        "items": audit.get("items"),
                        "attempts": [
                            {
                                "attempt": attempt.get("attempt"),
                                "modelRequested": attempt.get("modelRequested"),
                                "modelResponse": attempt.get("modelResponse"),
                                "responseId": attempt.get("responseId"),
                                "status": attempt.get("status"),
                            }
                            for attempt in audit.get("attempts", [])
                        ],
                    },
                }
            )

    summary = {
        "samples": len(results),
        "scoresMatched": sum(1 for item in results if item["scoreOk"]),
        "verdictsMatched": sum(item["verdictsMatched"] for item in results),
        "verdictsTotal": len(results) * len(ALL_ITEMS),
        "passed": all(item["scoreOk"] and item["itemsOk"] for item in results),
    }
    report = {
        "run": "20261214-rubric-retest",
        "runId": uuid.uuid4().hex[:6],
        "sha": args.sha,
        "modelRequested": get_settings().llm_model,
        "responseModels": sorted(
            {call["responseModel"] for call in calls if call["responseModel"]}
        ),
        "summary": summary,
        "samples": results,
        "calls": calls,
    }
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output, encoding="utf-8")
    print(output)
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
