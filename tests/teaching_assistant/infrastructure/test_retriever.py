"""检索适配器：向量库返回 -> 领域对象（metadata 映射是溯源的关键）。"""

from contexts.teaching_assistant.infrastructure.retriever import VectorChunkRetriever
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
