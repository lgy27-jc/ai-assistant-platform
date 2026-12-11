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


def test_search_maps_metadata_to_chunk(tmp_path):
    settings = _settings(tmp_path)
    build_collection(
        COLLECTION,
        ["多态指同一接口在不同类型上有不同实现。"],
        settings=settings,
        metadatas=[
            {
                "chapterId": "ch_py_2",
                "chapterTitle": "面向对象编程",
                "headingPath": "面向对象编程 > 多态",
            }
        ],
    )

    retriever = VectorChunkRetriever(collection=COLLECTION, settings=settings)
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
    retriever = VectorChunkRetriever(collection="never_built", settings=settings)

    assert retriever.search("任何问题", top_k=3, score_threshold=0.0) == []
