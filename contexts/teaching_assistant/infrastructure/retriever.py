"""向量检索适配器：把 shared.vectorstore 的返回映射成领域对象。

业务侧只认 `ChunkRetrieverPort`，因此这里可以随时替换为
「向量 + 关键词混合检索」，不影响用例与路由。

**多课程**：一门课一个集合（见 `catalog.py`），这里逐个查询、合并、按分数排序再截断。
集合列表在装配时定好（`catalog.collection_bases`），不在检索时一个个试——试一个
不存在的集合同样要付一次查询向量化的钱。

集合的 load 由 shared 统一负责：`shared.vectorstore.search_similar` 内部
`_ensure_loaded` 会在集合存在时先 `load_collection`，并按 `(milvus_uri, collection)`
在进程内只 load 一次。本适配器不再自己 load —— 多层各写一份不仅重复，
还会让同一进程对同一集合 load 两次。
"""

from collections.abc import Sequence

from shared.infrastructure.config import Settings
from shared.infrastructure.vectorstore import search_similar

from ..domain.models import Chunk, RetrievedChunk


class VectorChunkRetriever:
    """基于 Milvus（开发态 Lite）的多课程课件切片检索。"""

    def __init__(
        self, *, collections: Sequence[str], settings: Settings | None = None
    ) -> None:
        self._collections = tuple(collections)
        self._settings = settings

    def search(
        self, query: str, *, top_k: int, score_threshold: float
    ) -> list[RetrievedChunk]:
        hits: list[dict[str, object]] = []
        seen: set[str] = set()
        for base in self._collections:
            for hit in search_similar(
                base,
                query,
                settings=self._settings,
                top_k=top_k,
                score_threshold=score_threshold,
            ):
                text = str(hit.get("text") or "")
                # 同一份课件可能出现在两个课程目录，去重按正文，避免同一条重复占位
                if not text or text in seen:
                    continue
                seen.add(text)
                hits.append(hit)

        hits.sort(key=lambda item: float(item.get("score") or 0.0), reverse=True)

        results: list[RetrievedChunk] = []
        for hit in hits[:top_k]:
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
