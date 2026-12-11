"""向量检索适配器：把 shared.vectorstore 的返回映射成领域对象。

业务侧只认 `ChunkRetrieverPort`，因此这里可以随时替换为
「向量 + 关键词混合检索」，不影响用例与路由。

**为什么需要 `_ensure_loaded`**：Milvus 的集合在进程退出后会被 release，
新进程第一次 search 会直接报 `code=101 Collection is in state 'released'`。
shared 的 `search_similar` 只做 search 不做 load，所以在适配器里补一次
「进程内首次检索前 load_collection」。这段逻辑对真实 Milvus 服务同样必要
（多副本部署时集合也是按需 load 的）。
"""

import threading

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.vectorstore import (
    collection_name,
    get_client,
    search_similar,
)

from ..domain.models import Chunk, RetrievedChunk


class VectorChunkRetriever:
    """基于 Milvus（开发态 Lite）的课件切片检索。"""

    def __init__(self, *, collection: str, settings: Settings | None = None) -> None:
        self._collection = collection
        self._settings = settings
        self._loaded = False
        self._lock = threading.Lock()

    def search(
        self, query: str, *, top_k: int, score_threshold: float
    ) -> list[RetrievedChunk]:
        self._ensure_loaded_once()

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

    def _ensure_loaded_once(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            try:
                self._load_collection()
            except Exception:  # noqa: BLE001 - 集合可能还没建，交给 search 返回空
                pass
            self._loaded = True

    def _load_collection(self) -> None:
        settings = self._settings or get_settings()
        dimension = len(get_embeddings(settings).embed_query("dimension probe"))
        name = collection_name(self._collection, dimension)
        client = get_client(settings.milvus_uri)
        if client.has_collection(name):
            client.load_collection(collection_name=name)
