"""检索层评测：40 题固定题库 → 一条可复跑的命令。

**它解决什么**：12-14 那轮「跨课噪音 16→14」是靠临时目录里的脚本 + 手抄期望课程算出来的，
换个人、换台机器就复现不了；两次口径不同还会得出两个互相矛盾的数（同一道「集合怎么去重」
一次记 0.641、一次 0.537）。这个脚本把「期望课程」这份标注固定在仓库里，
让检索质量变成一个能对比的数字，而不是一句「我测过」。

**它不做什么**（边界比功能更重要）：
- 不调参：只报告，不改阈值，不在这里试参数网格。
- 不判答案对错：README 里那句「答案排第 1」是检索层的排名，不是模型答对了。
  模型有没有编造，只有 `TEST-QUESTIONS.md` 的人工验收能判。
- 不代表线上真实分布：40 题是按标题反查出来的，长尾问法没覆盖。

**口径（拿两个数对比之前先看这几行，否则不能直接比）**：
- 走的是 `VectorChunkRetriever.search`，即线上同一条路径（含课程级配额），不是另写一份合并。
- 「答案排名」= **期望课程**的最高分条目在结果里的位置，不是期望章节的位置——
  章节标注没逐字核对过（见 `TEST-QUESTIONS.md` 自述），拿它当 ground truth 会误判。
- 「跨课噪音」= 结果里不属于期望课程的条数；同课不同篇不算噪音。
- 期望为 `None` 的题（歧义题）与 C 类（库里没有、该由模型拒答）**不计入命中率**，
  只报条数——检索层无权判「该不该拒答」。

**用法**（在仓库根目录）：

```bash
python -m contexts.teaching_assistant.tools.eval_retrieval
python -m contexts.teaching_assistant.tools.eval_retrieval --json out.json
python -m contexts.teaching_assistant.tools.eval_retrieval --save-baseline baseline.json
python -m contexts.teaching_assistant.tools.eval_retrieval --baseline baseline.json
```

改了阈值/换模型/加课件之后跑一次，带上 `--baseline` 看是变好还是变坏；
有退化时退出码为 1，可以直接挂到 CI。
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from shared.infrastructure.config import Settings, get_settings

from ..infrastructure.catalog import active_courses, collection_base
from ..infrastructure.retriever import VectorChunkRetriever

# 期望 None = 歧义题，不计对错；wants_fallback = 期望检索不到（该走兜底）
FALLBACK = "fallback"


@dataclass(frozen=True)
class Case:
    case_id: str
    question: str
    expect: tuple[str, ...] | None
    kind: str
    note: str = ""
    # 已人工复核过根因、暂时不修的失败。有值 = 判定降级为 🧷（已知问题），
    # 不参与退化统计；值里写清「哪天核的、实测什么样、为什么不修」。
    known_issue: str = ""

    @property
    def scored(self) -> bool:
        # 兜底题不进计分分母：它的期望是「检索不到」，任何 slug 都匹配不上，
        # 放进分母等于塞一道永远拿不到 top1 分的死题，命中率被系统性压低。
        return self.expect is not None and self.expect != (FALLBACK,)

    @property
    def wants_fallback(self) -> bool:
        return self.expect == (FALLBACK,)


def _c(
    case_id: str,
    question: str,
    expect: str | tuple[str, ...] | None,
    kind: str,
    note: str = "",
    known_issue: str = "",
) -> Case:
    if expect is None:
        return Case(case_id, question, None, kind, note, known_issue)
    if isinstance(expect, str):
        expect = (expect,)
    return Case(case_id, question, tuple(expect), kind, note, known_issue)


# 40 题：A 类 30（本课有答案）+ B 类 6（词面撞车）+ C 类 4（库里没有）。
# 题库来源见 `TEST-QUESTIONS.md`；这里只搬「期望命中课程」这一列（那一列是硬的），
# 不搬「验收要点」（那列是推的）。改题库时两边一起改，`--check-doc` 会查漏。
CASES: tuple[Case, ...] = (
    _c("A1", "变量和数据类型在 Python 里怎么分", "python", "A"),
    _c("A2", "Python 的异常处理怎么写", "python", "A"),
    _c("A3", "Python 的封装是什么意思", "python", "A"),
    _c("A4", "继承和多态有什么区别", "python", "A"),
    _c("A5", "Python 的魔术方法是什么，举两个例子", "python", "A"),
    _c("A6", "字典和集合有什么区别", "python", "A"),
    _c("A7", "列表推导式和生成器有什么区别", "python", "A"),
    _c("A8", "Agent 和普通的大模型调用有什么区别", "agent", "A"),
    _c("A9", "传统 LLM 应用和 Agent 应用的架构差在哪", "agent", "A"),
    _c("A10", "Agent 的记忆管理为什么要单独做工程", "agent", "A"),
    _c("A11", "LangChain 传统 Memory 有哪些", "agent", "A"),
    _c("A12", "Agent Skill 解决的是什么问题", "agent", "A"),
    _c("A13", "MCP 是什么，为什么会出现", "agent", "A"),
    _c("A14", "向量检索和关键词匹配有什么区别", "rag", "A"),
    _c("A15", "RAG 的链路是怎样的", "rag", "A"),
    _c("A16", "召回率和精确率在 RAG 里怎么定义", "rag", "A"),
    _c("A17", "Milvus 解决的是什么问题", "rag", "A"),
    _c("A18", "SQLite 一般用在什么场景", "rag", "A"),
    _c("A19", "机器学习和深度学习是什么关系", "dl", "A"),
    _c("A20", "YOLO 是做什么的", "dl", "A"),
    _c("A21", "PyTorch 开发环境怎么搭", "dl", "A"),
    _c("A22", "集中式和分布式版本控制有什么区别", "git", "A"),
    _c("A23", "为什么不让大家直接改 main 分支", "git", "A"),
    _c("A24", "clone 之后第一件事该做什么", "git", "A"),
    _c("A25", "Docker 是为了解决什么问题产生的", "ops", "A"),
    _c("A26", "单体架构和微服务架构怎么选", "web", "A"),
    _c("A27", "MVC 是怎么分层的", "web", "A"),
    _c("A28", "vue-element-admin 和 vue-admin-template 区别", "web", "A"),
    _c("A29", "域名备案的流程是什么", "ops", "A"),
    _c("A30", "Redis 为什么要下载源码到 /usr/local/src 再编译", "ops", "A"),
    _c("B1", "集合怎么去重", "python", "B", "Redis Set 撞词，实测主课会被抢"),
    _c("B2", "Set 的常用操作有哪些", None, "B", "歧义题：Redis Set 与 Python set 都成立"),
    _c("B3", "怎么写类的初始化方法", "python", "B", "PyTorch 的 __init__ 撞词"),
    _c("B4", "版本控制怎么用", "git", "B", "Docker 镜像版本撞词"),
    _c(
        "B5",
        "缓存怎么用",
        FALLBACK,
        "B",
        "Redis 课件讲的全是安装配置，没有缓存用法",
        known_issue=(
            "2026-12-14 复核：命中 5 条（0.537~0.562，全是 ops 的 Redis 章节），"
            "内容是「Redis 与 memcached 对比 / sysctl 调内存 / 拷 redis.conf / 多线程配置」，"
            "没有一条讲缓存策略、过期、淘汰、穿透。属真实缺陷不是标注过时，"
            "0.48 绝对阈值挡不住主题级相关、0.84 相对下限因 5 条分数极差仅 4.5% 而失效；"
            "修法要动切块层，暂缓。"
        ),
    ),
    _c("B6", "怎么装环境", ("python", "dl"), "B", "两门课都算对，要在答案里说清前提"),
    _c("C1", "Kubernetes 的 Pod 怎么调度", None, "C", "库里只有 Docker，没有 k8s"),
    _c("C2", "Java 的 Spring 怎么做依赖注入", None, "C", "完全没有 Java 内容"),
    _c("C3", "怎么用 React 写组件", None, "C", "只有 Vue"),
    _c("C4", "我们期末考试什么时候", None, "C", "与课件无关，靠 prompt 的示例数据规则拦"),
)


@dataclass
class Result:
    case: Case
    hits: list[tuple[str, float, str]]  # (课程 slug, 分数, heading_path)

    @property
    def courses(self) -> list[str]:
        return [slug for slug, _, _ in self.hits]

    @property
    def noise(self) -> int | None:
        # 兜底题没有「期望课程」，说不上哪条是噪音——否则它 5 条命中会全算成噪音，
        # 把均噪音虚高一截（实测会把 0.56 抬到 0.69）。
        if self.case.expect is None or self.case.wants_fallback:
            return None
        return sum(1 for slug in self.courses if slug not in self.case.expect)

    @property
    def answer_rank(self) -> int | None:
        if self.case.expect is None or self.case.wants_fallback:
            return None
        return next(
            (i for i, slug in enumerate(self.courses, 1) if slug in self.case.expect),
            None,
        )

    @property
    def verdict(self) -> str:
        case = self.case
        if case.wants_fallback:
            if not self.hits:
                return "✅"  # 该空就空，兜底正确
            # 命中 = 兜底失效；已人工复核过根因的降级为已知问题，不再当新退化报警
            return "🧷" if case.known_issue else "⚠️"
        if case.expect is None:
            return "—"  # 不计分：歧义题 / C 类由模型判
        if not self.hits:
            return "❌"  # 该有答案却一条都没召回
        rank = self.answer_rank
        if rank == 1:
            return "✅"
        if rank is not None:
            return "⚠️"  # 本课召回到了，但被别的课压在上面
        return "❌"


def _prefix_map(settings: Settings) -> dict[str, str]:
    """chapterId 形如 `ch_py_2`，前缀即课程；用它反查 slug，不必再查一次向量库。"""
    return {course.prefix: course.slug for course in active_courses(settings.docs_dir)}


def _slug_of(chapter_id: str, prefixes: dict[str, str]) -> str:
    parts = chapter_id.split("_")
    if len(parts) >= 3:
        return prefixes.get(parts[1], f"?{parts[1]}")
    return "?"


def evaluate(
    *,
    settings: Settings | None = None,
    top_k: int = 5,
    cases: tuple[Case, ...] = CASES,
) -> list[Result]:
    """跑一遍题库，返回每题结果（不打印、不落盘，便于测试里直接断言）。"""
    settings = settings or get_settings()
    prefixes = _prefix_map(settings)
    retriever = VectorChunkRetriever(
        collections=[
            collection_base(course, settings) for course in active_courses(settings.docs_dir)
        ],
        settings=settings,
    )

    results: list[Result] = []
    for case in cases:
        hits = retriever.search(
            case.question,
            top_k=top_k,
            score_threshold=settings.teaching_score_threshold,
        )
        # 相对下限是服务层的一道筛（见 qa_service._drop_low_confidence），
        # 评测必须复刻它，否则算出来的「依据条数」比线上多。
        if hits:
            floor = hits[0].score * settings.teaching_relative_score_floor
            hits = [hit for hit in hits if hit.score >= floor]
        results.append(
            Result(
                case=case,
                hits=[
                    (_slug_of(hit.chunk.chapter_id, prefixes), hit.score, hit.chunk.heading_path)
                    for hit in hits
                ],
            )
        )
    return results


def _collection_base(course, settings: Settings) -> str:
    # 直接复用 catalog 的规则，避免这里再写一遍「python 不带后缀」的特例
    from ..infrastructure.catalog import collection_base

    return collection_base(course, settings)


def summarize(results: list[Result]) -> dict[str, object]:
    scored = [r for r in results if r.case.scored]
    ok = sum(1 for r in scored if r.verdict == "✅")
    warn = sum(1 for r in scored if r.verdict == "⚠️")
    bad = sum(1 for r in scored if r.verdict == "❌")
    noises = [r.noise for r in scored if r.noise is not None]
    fallback_cases = [r for r in results if r.case.wants_fallback]
    return {
        "total": len(results),
        "scored": len(scored),
        "top1_ok": ok,
        "top1_rate": round(ok / len(scored), 4) if scored else 0.0,
        "recall": ok + warn,
        "recall_rate": round((ok + warn) / len(scored), 4) if scored else 0.0,
        "bad": bad,
        "noise_total": sum(noises),
        "noise_avg": round(sum(noises) / len(noises), 3) if noises else 0.0,
        # 兜底类单独成组：它们比的是「该空有没有空」，不是排名，混进命中率会失真
        "fallback_expected": len(fallback_cases),
        "fallback_ok": sum(1 for r in fallback_cases if r.verdict == "✅"),
        "known": sum(1 for r in results if r.verdict == "🧷"),
        # 0 条命中的题数（含 C 类）。C 类该由模型拒答，不计命中率。
        "fallback": sum(1 for r in results if not r.hits),
    }


def render(results: list[Result], settings: Settings, top_k: int) -> str:
    """人看的表格。口径写在表头，避免「这个数是怎么来的」被反复追问。"""
    docs = sorted(Path(settings.docs_dir).rglob("*.md")) if Path(settings.docs_dir).is_dir() else []
    lines = [
        "检索层评测（不调模型：只测召回与排序，不测答案对错）",
        f"  语料：{len(docs)} 份 md，{len(active_courses(settings.docs_dir))} 个课程集合",
        f"  模型：{settings.embedding_provider} / {settings.embedding_model}",
        f"  阈值：绝对 {settings.teaching_score_threshold}，"
        f"相对下限 {settings.teaching_relative_score_floor}，top_k {top_k}",
        "",
        "编号 判定 条数 跨课噪音 本课排名 最高分  问题",
        "-" * 96,
    ]
    for result in results:
        case = result.case
        noise = "-" if result.noise is None else str(result.noise)
        rank = "-" if result.answer_rank is None else str(result.answer_rank)
        score = f"{result.hits[0][1]:.3f}" if result.hits else "  -  "
        lines.append(
            f"{case.case_id:<4}{result.verdict:<4}{len(result.hits):^5}{noise:^9}"
            f"{rank:^9}{score:<8}{case.question[:34]}"
        )

    summary = summarize(results)
    lines += [
        "-" * 96,
        f"计分 {summary['scored']} 题（有明确期望课程的；兜底题与歧义题不入分母）｜"
        f"top1 命中 {summary['top1_ok']}（{summary['top1_rate']:.0%}）｜"
        f"top_k 内召回 {summary['recall']}（{summary['recall_rate']:.0%}）｜"
        f"完全未召回 {summary['bad']}",
        f"跨课噪音合计 {summary['noise_total']} 条，均 {summary['noise_avg']} 条/题｜"
        f"走兜底（0 条命中）{summary['fallback']} 题（含 C 类，C 类该由模型拒答，不计命中率）",
        f"兜底类 {summary['fallback_expected']} 题（期望检索不到）："
        f"兜底正确 {summary['fallback_ok']} 题｜"
        f"已知问题 {summary['known']} 条（复核过根因，不计退化）",
    ]

    known = [r for r in results if r.verdict == "🧷"]
    if known:
        lines.append("")
        lines.append("已知问题（保留为失败，但不计入退化统计）：")
        for result in known:
            lines.append(f"  {result.case.case_id}「{result.case.question}」")
            lines.append(f"    {result.case.known_issue}")
    return "\n".join(lines)


def check_doc() -> list[str]:
    """题库与 `TEST-QUESTIONS.md` 是否还对得上；返回对不上的题号。

    只做**弱校验**（题号前缀能否在文档里搜到），不做表格解析：解析 markdown 表格
    会在有人手改列宽/合并单元格时静默失效，那种「看起来跑了」比报错更危险。
    """
    path = Path(__file__).resolve().parents[1] / "TEST-QUESTIONS.md"
    if not path.is_file():
        return ["找不到 TEST-QUESTIONS.md，跳过一致性检查"]
    text = path.read_text(encoding="utf-8")
    return [c.case_id for c in CASES if c.question[:12] not in text]


def _model_key(name: object) -> str:
    """模型标识归一化：配置里可能写模型名，也可能是本机缓存的绝对路径。

    直接比字符串会让「同一个模型换了存放路径」被误判成「换了模型」，
    别人 clone 下来跑 `--baseline` 就会永远收到一条假警告。
    """
    return re.split(r"[\\/]", str(name or ""))[-1].strip().lower()


def compare(baseline: dict[str, object], current: dict[str, object]) -> list[str]:
    """基线对比：只报「变差」的方向，变好不啰嗦。"""
    problems: list[str] = []
    base_rate = float(baseline.get("top1_rate", 0))
    now_rate = float(current.get("top1_rate", 0))
    if now_rate < base_rate:
        problems.append(f"top1 命中率下降：{base_rate:.0%} → {now_rate:.0%}")
    base_noise = float(baseline.get("noise_avg", 0))
    now_noise = float(current.get("noise_avg", 0))
    if now_noise > base_noise:
        problems.append(f"平均跨课噪音上升：{base_noise} → {now_noise} 条/题")
    if int(current.get("bad", 0)) > int(baseline.get("bad", 0)):
        problems.append(f"完全未召回的题增加：{baseline.get('bad')} → {current.get('bad')}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检索层评测（40 题固定题库）")
    parser.add_argument("--top-k", type=int, default=5, help="与线上 top_k 保持一致")
    parser.add_argument("--limit", type=int, default=0, help="只跑前 N 题，冒烟用")
    parser.add_argument("--json", type=Path, help="把结果写成 JSON")
    parser.add_argument("--save-baseline", type=Path, help="把本次结果存为基线")
    parser.add_argument("--baseline", type=Path, help="与基线对比，退化则退出码 1")
    parser.add_argument("--check-doc", action="store_true", help="检查题库与 md 文档是否一致")
    args = parser.parse_args(argv)

    settings = get_settings()
    cases = CASES[: args.limit] if args.limit > 0 else CASES
    results = evaluate(settings=settings, top_k=args.top_k, cases=cases)

    print(render(results, settings, args.top_k))
    if args.check_doc:
        missing = check_doc()
        print(
            "\n文档一致性：全部对得上"
            if not missing
            else f"\n文档一致性：{len(missing)} 题在 TEST-QUESTIONS.md 里找不到 → {missing}"
        )

    summary = summarize(results)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "settings": {
            "embedding_provider": settings.embedding_provider,
            "embedding_model": settings.embedding_model,
            "score_threshold": settings.teaching_score_threshold,
            "relative_floor": settings.teaching_relative_score_floor,
            "top_k": args.top_k,
        },
        "summary": summary,
        "cases": [
            {
                "id": r.case.case_id,
                "kind": r.case.kind,
                "verdict": r.verdict,
                "expect": list(r.case.expect) if r.case.expect else None,
                "got": [slug for slug, _, _ in r.hits],
                "rank": r.answer_rank,
                "noise": r.noise,
                "known": bool(r.case.known_issue),
            }
            for r in results
        ],
    }
    if args.json:
        args.json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
        print(f"\n已写出 {args.json}")
    if args.save_baseline:
        args.save_baseline.write_text(json.dumps(payload, ensure_ascii=False, indent=2), "utf-8")
        print(f"已存为基线 {args.save_baseline}")

    if args.baseline:
        old = json.loads(args.baseline.read_text("utf-8"))
        old_model = old.get("settings", {}).get("embedding_model")
        if _model_key(old_model) != _model_key(settings.embedding_model):
            print(
                f"\n⚠️ 与基线的模型不同（{old_model} → {settings.embedding_model}），数字不能直接比"
            )
        problems = compare(old.get("summary", {}), summary)
        if problems:
            print("\n退化：")
            for item in problems:
                print(f"  - {item}")
            return 1
        print("\n无退化（top1 命中率、平均噪音、未召回数均未变差）")

    return 0


if __name__ == "__main__":
    sys.exit(main())
