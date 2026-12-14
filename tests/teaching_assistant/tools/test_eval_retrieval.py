"""评测脚本的判分逻辑：判定、聚合、基线对比、文档一致性。

**不测 `evaluate()`**：它要真起模型和向量库，属于「跑一次看报告」的事，
放进单测只会让每次提交都多花两分钟，而且测的是 milvus 不是我们的逻辑。
这里只盯纯函数——判分规则错了，报告再漂亮也是错的。
"""

from contexts.teaching_assistant.tools.eval_retrieval import (
    CASES,
    FALLBACK,
    Case,
    Result,
    _model_key,
    check_doc,
    compare,
    summarize,
)


def _result(case_id: str, expect, hits, known_issue: str = ""):
    case = Case(case_id, "问题", expect, "A", "", known_issue)
    return Result(case=case, hits=[(slug, score, "") for slug, score in hits])


def test_top1_is_ok_and_second_place_is_a_warning():
    top = _result("X1", ("python",), [("python", 0.7), ("dl", 0.6)])
    second = _result("X2", ("python",), [("dl", 0.7), ("python", 0.6)])
    missing = _result("X3", ("python",), [("dl", 0.7), ("agent", 0.6)])

    assert top.verdict == "✅"
    assert top.answer_rank == 1
    assert second.verdict == "⚠️"
    assert second.answer_rank == 2
    assert missing.verdict == "❌"
    assert missing.answer_rank is None


def test_no_hits_at_all_is_a_failure_when_answer_expected():
    # 该有答案却 0 条 → 走兜底，这是 ❌ 不是「无关」
    assert _result("X4", ("python",), []).verdict == "❌"


def test_fallback_expectation_inverts_the_judgement():
    # B5 这类题要的是「检索不到」：空算对，命中算兜底失效
    assert _result("X5", (FALLBACK,), []).verdict == "✅"
    assert _result("X5", (FALLBACK,), [("ops", 0.5)]).verdict == "⚠️"


def test_known_issue_downgrades_the_alarm_but_not_the_failure():
    # 复核过根因的兜底失效：显示 🧷 而不是 ⚠️，仍算失败，只是不再当新退化
    hit = _result("X5", (FALLBACK,), [("ops", 0.5)], known_issue="已复核：ops 的 Redis 安装配置")

    assert hit.verdict == "🧷"
    # 兜底题没有期望课程，它的 5 条命中不能被算成「跨课噪音」
    assert hit.noise is None
    assert hit.answer_rank is None

    summary = summarize([hit])
    assert summary["known"] == 1
    assert summary["fallback_expected"] == 1
    assert summary["fallback_ok"] == 0
    assert summary["scored"] == 0


def test_fallback_cases_stay_out_of_the_scoring_denominator():
    # 兜底题的期望是「检索不到」，任何 slug 都匹配不上；放进分母等于塞一道死题
    results = [
        _result("X11", ("python",), [("python", 0.7)]),
        _result("X12", (FALLBACK,), [("ops", 0.5)], known_issue="已知"),
    ]

    summary = summarize(results)

    assert summary["scored"] == 1
    assert summary["top1_rate"] == 1.0
    assert summary["noise_total"] == 0


def test_ambiguous_case_is_not_scored_but_still_shows_hits():
    result = _result("X6", None, [("ops", 0.6), ("python", 0.59)])

    assert result.verdict == "—"
    assert result.noise is None  # 没有期望课程就谈不上「噪音」
    assert summarize([result])["scored"] == 0


def test_multi_course_expectation_accepts_either():
    # B6「怎么装环境」：python 与 dl 都算对
    assert _result("X7", ("python", "dl"), [("dl", 0.6)]).verdict == "✅"
    assert _result("X7", ("python", "dl"), [("ops", 0.6), ("dl", 0.5)]).verdict == "⚠️"


def test_summarize_counts_only_scored_cases():
    results = [
        _result("X8", ("python",), [("python", 0.7)]),
        _result("X8", ("python",), [("dl", 0.7), ("python", 0.6)]),
        _result("X9", ("python",), [("dl", 0.7)]),
        _result("X10", None, [("ops", 0.6)]),
    ]

    summary = summarize(results)

    assert summary["total"] == 4
    assert summary["scored"] == 3  # None 那条不参与
    assert summary["top1_ok"] == 1
    assert round(summary["top1_rate"], 3) == 0.333
    assert summary["recall"] == 2
    assert summary["noise_total"] == 2  # ⚠️ 那条 1 条 + ❌ 那条（全是别的课）1 条
    assert summary["fallback"] == 0


def test_compare_reports_only_regressions():
    base = {"top1_rate": 0.9, "noise_avg": 0.6, "bad": 0}

    assert compare(base, {"top1_rate": 0.9, "noise_avg": 0.6, "bad": 0}) == []
    assert compare(base, {"top1_rate": 0.95, "noise_avg": 0.4, "bad": 0}) == []

    problems = compare(base, {"top1_rate": 0.8, "noise_avg": 0.9, "bad": 2})
    assert len(problems) == 3


def test_model_key_ignores_the_local_path():
    # 别人 clone 后模型放在别的目录，不能因此报「换了模型、数字不能比」
    assert _model_key("C:/Users/a/models/bge-base-zh-v1.5") == "bge-base-zh-v1.5"
    assert _model_key(r"D:\models\bge-base-zh-v1.5") == "bge-base-zh-v1.5"
    assert _model_key("bge-base-zh-v1.5") == "bge-base-zh-v1.5"
    assert _model_key("BAAI/BGE-M3") == "bge-m3"
    assert _model_key(None) == ""


def test_case_bank_matches_the_markdown_doc():
    # 题库改了忘改文档（或反过来）时，这里会先报出来，而不是等某个数悄悄变了
    assert check_doc() == []


def test_case_bank_has_expected_shape():
    assert len(CASES) == 40
    scored = [c for c in CASES if c.scored]
    # 40 减去：4 道 C 类、1 道歧义题（B2）、1 道兜底题（B5）
    assert len(scored) == 34
    assert {c.kind for c in CASES} == {"A", "B", "C"}


def test_case_bank_marks_the_reviewed_known_issue():
    # B5 是唯一一条人工复核后决定「不修、只记录」的题
    known = [c for c in CASES if c.known_issue]
    assert [c.case_id for c in known] == ["B5"]
    assert known[0].wants_fallback
    assert "复盘" not in known[0].known_issue  # 占位检查：不是空模板
