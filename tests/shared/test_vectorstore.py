"""统一向量库入口单测：fake embedding + Milvus Lite 本地文件。"""

from shared.infrastructure.config import Settings
from shared.infrastructure.vectorstore import (
    build_collection,
    collection_name,
    search_similar,
)


def _settings(tmp_path, **overrides) -> Settings:
    return Settings(
        milvus_uri=str(tmp_path / "test_milvus.db"),
        embedding_provider="fake",
        retrieval_score_threshold=0.0,
        **overrides,
    )


def test_collection_name_includes_dimension():
    assert collection_name("sales_faq", 8) == "sales_faq_d8"
    assert collection_name("sales_faq", 1024) == "sales_faq_d1024"


def test_build_and_search(tmp_path):
    settings = _settings(tmp_path)
    texts = ["决策树是一种分类模型", "随机森林由多棵决策树组成"]
    name = build_collection(
        "teaching_assistant_chunks",
        texts,
        settings=settings,
        metadatas=[{"chapterId": "ch_1"}, {"chapterId": "ch_2"}],
    )

    assert name == "teaching_assistant_chunks_d8"
    hits = search_similar("teaching_assistant_chunks", "决策树", settings=settings, top_k=2)
    assert len(hits) == 2
    assert {"id", "score", "text", "metadata"} <= hits[0].keys()
    assert hits[0]["text"] in texts
    assert hits[0]["metadata"] in ({"chapterId": "ch_1"}, {"chapterId": "ch_2"})
    assert all(isinstance(hit["score"], float) for hit in hits)


def test_search_missing_collection_returns_empty(tmp_path):
    settings = _settings(tmp_path, faq_collection="empty_faq")
    assert search_similar("empty_faq", "任意问题", settings=settings) == []

def test_search_loads_collection_once(monkeypatch, tmp_path):
    """集合在进程重启后可能处于 released；首次 search 必须 load，且只 load 一次。"""
    from shared.infrastructure import vectorstore

    class FakeClient:
        def __init__(self) -> None:
            self.loads = 0

        def has_collection(self, name: str) -> bool:
            return True

        def load_collection(self, *, collection_name: str) -> None:
            self.loads += 1

        def search(self, **kwargs):
            return [[]]

    class FakeEmbeddings:
        def embed_query(self, text: str) -> list[float]:
            return [0.0] * 8

    settings = Settings(
        milvus_uri=str(tmp_path / "load_milvus.db"),
        embedding_provider="fake",
    )
    client = FakeClient()
    vectorstore.clear_client_cache()
    monkeypatch.setattr(vectorstore, "get_client", lambda uri: client)
    monkeypatch.setattr(vectorstore, "get_embeddings", lambda settings: FakeEmbeddings())

    assert vectorstore.search_similar("load_test", "q", settings=settings) == []
    assert vectorstore.search_similar("load_test", "q", settings=settings) == []
    assert client.loads == 1
