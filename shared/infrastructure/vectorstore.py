"""统一向量库入口（组长维护）。

开发：Milvus Lite，数据落在本地 `./milvus.db`，零服务、零配置。
上线：只改 `MILVUS_URI` 指向 Milvus 服务，业务代码不变。

集合名自动带向量维度后缀（如 `sales_faq_d8` / `sales_faq_d1024`），
因此切换 embedding provider 不会把不同维度的向量混进同一集合。

组员只需要 `build_collection` / `search_similar` / `drop_collection` 三个高层函数，
不必直接操作 pymilvus。
"""

import threading
from functools import lru_cache
from typing import Any

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.embeddings import get_embeddings

_loaded_collections: set[tuple[str, str]] = set()
_loaded_lock = threading.Lock()


@lru_cache(maxsize=4)
def get_client(uri: str) -> Any:
    """按 URI 复用 MilvusClient（本地 Lite 与服务共用同一 API）。

    Windows 注意：pymilvus 在 import 时通过 python-dotenv 读取 `.env` 的 `MILVUS_URI`，
    并按 `http(s)://host` 解析；本项目用同名变量存本地 Lite 路径（如 `./milvus.db`），
    会直接抛 ConnectionConfigException。导入期间把它临时替换成合法的 HTTP URI，
    导入后再还原；真正的本地路径仍由下面的 `MilvusClient(uri=uri)` 显式传入。
    """
    import os

    saved_uri = os.environ.get("MILVUS_URI")
    os.environ["MILVUS_URI"] = "http://127.0.0.1:19530"
    try:
        from pymilvus import MilvusClient
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "向量库需要 pymilvus；开发态还需安装 milvus-lite（见 requirements.txt）"
        ) from exc
    finally:
        if saved_uri is None:
            os.environ.pop("MILVUS_URI", None)
        else:
            os.environ["MILVUS_URI"] = saved_uri
    return MilvusClient(uri=uri)


def collection_name(base: str, dim: int) -> str:
    """返回带维度的实际集合名。"""
    return f"{base}_d{dim}"


def clear_client_cache() -> None:
    """清空 MilvusClient 与已 load 集合缓存（测试切换临时库路径时调用）。"""
    cache_clear = getattr(get_client, "cache_clear", None)
    if callable(cache_clear):
        cache_clear()
    with _loaded_lock:
        _loaded_collections.clear()


def _ensure_loaded(client: Any, uri: str, name: str) -> None:
    """确保集合处于 loaded；进程内按 (uri, collection) 只 load 一次。"""
    key = (uri, name)
    if key in _loaded_collections:
        return
    with _loaded_lock:
        if key in _loaded_collections:
            return
        # Milvus 进程重启/多副本时集合可能处于 released；search 前必须 load。
        client.load_collection(collection_name=name)
        _loaded_collections.add(key)


def ensure_collection(client: Any, name: str, dim: int) -> None:
    """集合不存在则按 COSINE 相似度创建（幂等）。"""
    if not client.has_collection(name):
        client.create_collection(collection_name=name, dimension=dim, metric_type="COSINE")


def upsert(
    client: Any,
    name: str,
    ids: list[int],
    vectors: list[list[float]],
    texts: list[str],
    metadatas: list[dict[str, Any]] | None = None,
) -> None:
    """批量写入/覆盖向量与原文；metadata 以 JSON 字符串存储，兼容 Lite 动态字段。"""
    import json

    rows: list[dict[str, Any]] = []
    for i, (row_id, vector, text) in enumerate(zip(ids, vectors, texts, strict=True)):
        row: dict[str, Any] = {"id": row_id, "vector": vector, "text": text}
        if metadatas is not None:
            row["metadata"] = json.dumps(metadatas[i], ensure_ascii=False)
        rows.append(row)
    client.upsert(collection_name=name, data=rows)


def search(
    client: Any,
    name: str,
    query_vector: list[float],
    *,
    top_k: int = 5,
    score_threshold: float = 0.0,
) -> list[dict[str, Any]]:
    """返回 [{id, score, text, metadata}, ...]，按相似度降序并过滤低分。"""
    import json

    raw = client.search(
        collection_name=name,
        data=[query_vector],
        limit=top_k,
        output_fields=["text", "metadata"],
    )
    hits: list[dict[str, Any]] = []
    for group in raw:
        for hit in group:
            score = float(hit.get("distance", 0.0))
            if score < score_threshold:
                continue
            entity = hit.get("entity", {}) or {}
            metadata_raw = entity.get("metadata")
            hits.append(
                {
                    "id": hit.get("id"),
                    "score": score,
                    "text": entity.get("text", ""),
                    "metadata": json.loads(metadata_raw) if metadata_raw else {},
                }
            )
    return hits


def build_collection(
    base: str,
    texts: list[str],
    *,
    settings: Settings | None = None,
    metadatas: list[dict[str, Any]] | None = None,
    ids: list[int] | None = None,
) -> str:
    """高层入口：向量化 texts 并写入集合，返回实际集合名。

    用于助教课件切块入库、售前 FAQ 入库；调用方无需关心 embedding 维度。
    """
    settings = settings or get_settings()
    embedder = get_embeddings(settings)
    vectors = embedder.embed_documents(texts)
    if not vectors:
        return base
    dim = len(vectors[0])
    name = collection_name(base, dim)
    client = get_client(settings.milvus_uri)
    ensure_collection(client, name, dim)
    upsert(client, name, ids or list(range(1, len(texts) + 1)), vectors, texts, metadatas)
    return name


def search_similar(
    base: str,
    query: str,
    *,
    settings: Settings | None = None,
    top_k: int | None = None,
    score_threshold: float | None = None,
) -> list[dict[str, Any]]:
    """高层入口：向量化 query 并检索，未指定阈值时取全局配置。"""
    settings = settings or get_settings()
    embedder = get_embeddings(settings)
    query_vector = embedder.embed_query(query)
    dim = len(query_vector)
    name = collection_name(base, dim)
    client = get_client(settings.milvus_uri)
    if not client.has_collection(name):
        return []
    _ensure_loaded(client, settings.milvus_uri, name)
    provider = settings.embedding_provider.strip().lower()
    if score_threshold is not None:
        effective_threshold = score_threshold
    elif provider in {"fake", "mock", "none", ""}:
        # 假向量没有语义，余弦可能为负；默认关闭阈值过滤，保证流程可跑通。
        effective_threshold = -1.0
    else:
        effective_threshold = settings.retrieval_score_threshold

    return search(
        client,
        name,
        query_vector,
        top_k=top_k if top_k is not None else settings.retrieval_top_k,
        score_threshold=effective_threshold,
    )


def collection_exists(base: str, *, settings: Settings | None = None) -> bool:
    """集合是否已建（后台/重建脚本用来判断是否需要重建）。"""
    settings = settings or get_settings()
    dim = len(get_embeddings(settings).embed_query("dimension probe"))
    return get_client(settings.milvus_uri).has_collection(collection_name(base, dim))


def drop_collection(base: str, *, settings: Settings | None = None) -> bool:
    """删除集合（重建知识库/测试清理用），返回是否真的删除了。"""
    settings = settings or get_settings()
    dim = len(get_embeddings(settings).embed_query("dimension probe"))
    name = collection_name(base, dim)
    client = get_client(settings.milvus_uri)
    if not client.has_collection(name):
        return False
    client.drop_collection(collection_name=name)
    with _loaded_lock:
        _loaded_collections.discard((settings.milvus_uri, name))
    return True
