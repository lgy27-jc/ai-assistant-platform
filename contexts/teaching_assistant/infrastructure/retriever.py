"""向量检索适配器：把 shared.vectorstore 的返回映射成领域对象。

业务侧只认 `ChunkRetrieverPort`，因此这里可以随时替换为
「向量 + 关键词混合检索」，不影响用例与路由。

集合的 load 由 shared 统一负责：`shared.vectorstore.search_similar` 内部
`_ensure_loaded` 会在集合存在时先 `load_collection`，并按 `(milvus_uri, collection)`
在进程内只 load 一次。本适配器不再自己 load —— 多层各写一份不仅重复，
还会让同一进程对同一集合 load 两次。
"""

from shared.infrastructure.config import Settings
from shared.infrastructure.vectorstore import search_similar

from ..domain.models import Chunk, RetrievedChunk


class VectorChunkRetriever:
    """基于 Milvus（开发态 Lite）的课件切片检索。"""

    def __init__(self, *, collection: str, settings: Settings | None = None) -> None:
        self._collection = collection
        self._settings = settings

    def search(
        self, query: str, *, top_k: int, score_threshold: float
    ) -> list[RetrievedChunk]:
        hits = search_similar(
            self._collection,
            query,
            settings=self._settings,
            top_k=top_k,
            score_threshold=score_threshold,
        )
        results: list[RetrievedChunk] = []
        for hit in hits:
            metadata = hit.get("metadata") or {}
            results.append(
                RetrievedChunk(
                    chunk=Chunk(
                        text=str(hit.get("text") or ""),
                        chapter_id=str(metadata.get("chapterId") or ""),
                        chapter_title=str(metadata.get("chapterTitle") or ""),
                        heading_path=str(metadata.get("headingPath") or ""),
                    ),
                    score=float(hit.get("score") or 0.0),
                )
            )
        return results
