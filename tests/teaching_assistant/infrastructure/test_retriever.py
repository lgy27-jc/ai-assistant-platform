"""检索适配器：向量库返回 -> 领域对象（metadata 映射是溯源的关键）。"""

from contexts.teaching_assistant.infrastructure.retriever import (
    PRIMARY_COURSE_MARGIN,
    VectorChunkRetriever,
    _select_by_course,
)
from shared.infrastructure.config import Settings
from shared.infrastructure.vectorstore import build_collection

COLLECTION = "teaching_assistant_chunks_test"


def _settings(tmp_path) -> Settings:
    return Settings(
        milvus_uri=str(tmp_path / "teaching.db"),
        embedding_provider="fake",
        teaching_score_threshold=0.0,
    )


def _seed(base: str, text: str, chapter: tuple[str, str, str], tmp_path) -> None:
    chapter_id, title, heading = chapter
    build_collection(
        base,
        [text],
        settings=_settings(tmp_path),
        metadatas=[
            {"chapterId": chapter_id, "chapterTitle": title, "headingPath": heading}
        ],
    )


def test_search_maps_metadata_to_chunk(tmp_path):
    settings = _settings(tmp_path)
    _seed(
        COLLECTION,
        "多态指同一接口在不同类型上有不同实现。",
        ("ch_py_2", "面向对象编程", "面向对象编程 > 多态"),
        tmp_path,
    )

    retriever = VectorChunkRetriever(collections=[COLLECTION], settings=settings)
    # fake 向量没有语义，阈值放到 -1 保证链路可跑通（真实 BGE-M3 用配置阈值）
    hits = retriever.search("什么是多态", top_k=3, score_threshold=-1.0)

    assert hits
    top = hits[0]
    assert top.chunk.chapter_id == "ch_py_2"
    assert top.chunk.chapter_title == "面向对象编程"
    assert top.chunk.heading_path == "面向对象编程 > 多态"
    assert "多态" in top.chunk.text
    assert isinstance(top.score, float)


def test_search_on_missing_collection_returns_empty(tmp_path):
    settings = _settings(tmp_path)
    retriever = VectorChunkRetriever(collections=["never_built"], settings=settings)

    assert retriever.search("任何问题", top_k=3, score_threshold=0.0) == []


def test_search_merges_all_courses_and_sorts_by_score(tmp_path):
    settings = _settings(tmp_path)
    _seed(
        COLLECTION,
        "多态指同一接口在不同类型上有不同实现。",
        ("ch_py_2", "面向对象编程", "面向对象编程 > 多态"),
        tmp_path,
    )
    _seed(
        f"{COLLECTION}_agent",
        "LangGraph 用状态图编排多步 Agent 流程。",
        ("ch_agent_4", "LangGraph", "LangGraph > 1 状态图"),
        tmp_path,
    )

    retriever = VectorChunkRetriever(
        collections=[COLLECTION, f"{COLLECTION}_agent"], settings=settings
    )
    hits = retriever.search("多态和 LangGraph", top_k=5, score_threshold=-1.0)

    # 两个集合的命中都要出现，否则「问哪门课就只答那门课」
    assert {hit.chunk.chapter_id for hit in hits} == {"ch_py_2", "ch_agent_4"}
    assert [hit.score for hit in hits] == sorted(
        (hit.score for hit in hits), reverse=True
    )


def test_search_cuts_to_top_k_across_collections(tmp_path):
    settings = _settings(tmp_path)
    _seed(
        COLLECTION,
        "Python 的列表是可变的。",
        ("ch_py_3", "数据结构", "数据结构 > 列表"),
        tmp_path,
    )
    _seed(
        f"{COLLECTION}_agent",
        "LangGraph 用状态图编排多步 Agent 流程。",
        ("ch_agent_4", "LangGraph", "LangGraph > 1 状态图"),
        tmp_path,
    )

    retriever = VectorChunkRetriever(
        collections=[COLLECTION, f"{COLLECTION}_agent"], settings=settings
    )
    hits = retriever.search("随便问", top_k=1, score_threshold=-1.0)

    # 每个集合各查一次，但对外只给 top_k 条，不能返回 2 条
    assert len(hits) == 1


def test_search_dedupes_same_chunk_across_collections(tmp_path):
    settings = _settings(tmp_path)
    text = "多态指同一接口在不同类型上有不同实现。"
    chapter = ("ch_py_2", "面向对象编程", "面向对象编程 > 多态")
    _seed(COLLECTION, text, chapter, tmp_path)
    _seed(f"{COLLECTION}_agent", text, chapter, tmp_path)

    retriever = VectorChunkRetriever(
        collections=[COLLECTION, f"{COLLECTION}_agent"], settings=settings
    )
    hits = retriever.search("什么是多态", top_k=5, score_threshold=-1.0)

    # 同一份资料被放进两个课程目录时，不能同一条重复占两个位置
    assert len(hits) == 1


# ---- 合并阶段的课程级配额（纯函数，不碰向量库，分数完全可控）----


def _hit(score: float, heading: str) -> dict[str, object]:
    return {"score": score, "text": heading, "metadata": {"headingPath": heading}}


def _headings(picked: list[dict[str, object]]) -> list[str]:
    return [str((hit.get("metadata") or {})["headingPath"]) for hit in picked]


def test_primary_course_keeps_quota_when_clearly_ahead():
    # 复刻「Python 的封装」：主课 1 条高分，另一门课 4 条略低分占满后四位
    tagged = [
        ("py", _hit(0.618, "面向对象编程 > 2. 封装")),
        ("dl", _hit(0.577, "Pytorch > 1.2 Anaconda 的下载与安装")),
        ("agent", _hit(0.562, "MCP > 2.2 安装依赖")),
        ("dl", _hit(0.554, "Pytorch > 1.3.7 进入 Anaconda 自带环境")),
        ("dl", _hit(0.554, "Pytorch > 1.5 直接创建和激活环境")),
        ("py", _hit(0.541, "面向对象编程 > 2.1 私有属性")),
        ("py", _hit(0.529, "面向对象编程 > 3. 继承")),
    ]

    picked = _select_by_course(tagged, top_k=5)

    # 主课保底 ceil(5*0.6)=3 条：跨课噪音从 4 条降到 2 条。
    # 保底只保证**入选**，不保证排在前三——排序仍按分数，否则 0.529 会压过 0.577。
    own = [hit for course, hit in tagged if course == "py" and hit in picked]
    assert [hit["score"] for hit in own] == [0.618, 0.541, 0.529]
    assert len(picked) == 5
    assert [hit["score"] for hit in picked] == sorted(
        (hit["score"] for hit in picked), reverse=True
    )


def test_ambiguous_top_course_keeps_pure_score_order():
    # 复刻「集合怎么去重」：ops 0.583 只比次课 0.551 高 5.5%，低于 6% 门槛。
    # 这时**必须**保持原行为——主课判错时给配额会把 python 的答案彻底挤出候选。
    tagged = [
        ("ops", _hit(0.583, "Redis（第1部分） > 9.4 操作 set 集合数据（作业）")),
        ("git", _hit(0.551, "Git(第1部分) > 11.6 git merge dev 合并分支")),
        ("dl", _hit(0.540, "Pytorch > 6.1.4 squeeze 和 unsqueeze 函数的用法")),
        ("py", _hit(0.537, "常用数据结构 > 4. 集合 set")),
        ("dl", _hit(0.530, "Pytorch > 6.1.1 reshape 函数的用法")),
        ("py", _hit(0.501, "常用数据结构 > 3. 字典 dict")),
    ]

    picked = _select_by_course(tagged, top_k=5)

    assert _headings(picked) == [
        "Redis（第1部分） > 9.4 操作 set 集合数据（作业）",
        "Git(第1部分) > 11.6 git merge dev 合并分支",
        "Pytorch > 6.1.4 squeeze 和 unsqueeze 函数的用法",
        "常用数据结构 > 4. 集合 set",
        "Pytorch > 6.1.1 reshape 函数的用法",
    ]


def test_margin_boundary_is_inclusive():
    # 比值正好等于门槛时算「主课明确」，用边界值钉住，避免以后有人改成 < 又不自知
    second = 0.5
    tagged = [
        ("py", _hit(second * PRIMARY_COURSE_MARGIN, "常用数据结构 > 4. 集合 set")),
        ("ops", _hit(second, "Redis > 9.4 操作 set 集合数据")),
        ("py", _hit(0.49, "常用数据结构 > 5. 推导式与生成器")),
        ("py", _hit(0.48, "常用数据结构 > 1. 列表 list")),
    ]

    picked = _select_by_course(tagged, top_k=3)

    assert _headings(picked)[0] == "常用数据结构 > 4. 集合 set"
    assert _headings(picked).count("Redis > 9.4 操作 set 集合数据") == 1


def test_quota_falls_back_when_primary_has_too_few_hits():
    # 主课只有 1 条候选时配额凑不满，剩余名额必须让给其他课，不能返回 1 条就完事
    tagged = [
        ("py", _hit(0.700, "常用数据结构 > 4. 集合 set")),
        ("dl", _hit(0.600, "Pytorch > 1.2 Anaconda 的下载与安装")),
        ("dl", _hit(0.590, "Pytorch > 1.3.7 进入环境")),
        ("agent", _hit(0.580, "MCP > 2.2 安装依赖")),
    ]

    picked = _select_by_course(tagged, top_k=4)

    assert len(picked) == 4
    assert _headings(picked)[0] == "常用数据结构 > 4. 集合 set"


def test_empty_hits_return_empty():
    assert _select_by_course([], top_k=5) == []


def test_single_course_hits_are_not_reshuffled():
    # 只有一门课有命中时，配额不该改变任何东西（runner_up 缺失的分支）
    tagged = [
        ("py", _hit(0.53, "常用数据结构 > 3. 字典 dict")),
        ("py", _hit(0.61, "常用数据结构 > 4. 集合 set")),
    ]

    assert _headings(_select_by_course(tagged, top_k=5)) == [
        "常用数据结构 > 4. 集合 set",
        "常用数据结构 > 3. 字典 dict",
    ]
