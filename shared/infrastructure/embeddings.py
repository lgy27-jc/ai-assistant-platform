"""Embedding 工厂：统一 sales / teaching 的向量化入口。

- ``local``（企业级默认）：直接用 sentence-transformers 加载 BGE-M3
  （``BAAI/bge-m3``，1024 维），进程内单例、向量归一化，不依赖 langchain。
- ``fake``：确定性假向量，仅自动化测试/链路联调使用，禁止生产默认。

重量级依赖按需导入，未安装时给出可操作的错误信息。
"""

import hashlib
import os
from functools import lru_cache
from typing import Any

from shared.infrastructure.config import Settings, get_settings


class FakeEmbeddings:
    """确定性假向量（仅测试用）：相同文本得到相同向量。"""

    dimension: int = 8

    def _vector(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [
            ((digest[i % len(digest)] / 255.0) * 2 - 1)
            for i in range(self.dimension)
        ]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class SentenceTransformerEmbeddings:
    """sentence-transformers 适配层，暴露 embed_documents / embed_query 协议。"""

    def __init__(self, model_name: str, device: str, use_float16: bool = False) -> None:
        # 国内网络默认走镜像；用户可通过环境变量覆盖。
        os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "使用 embedding_provider=local 需要 sentence-transformers；"
                "请执行 pip install -r requirements.txt"
            ) from exc
        self._model = SentenceTransformer(model_name, device=device)
        if use_float16:
            self._model.half()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(
            list(texts), normalize_embeddings=True, convert_to_numpy=True
        )
        return [v.tolist() for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self._model.encode(
            text, normalize_embeddings=True, convert_to_numpy=True
        ).tolist()


@lru_cache(maxsize=2)
def _local_embeddings(model_name: str, device: str, float16: bool) -> Any:
    return SentenceTransformerEmbeddings(model_name, device, float16)


def get_embeddings(settings: Settings | None = None) -> Any:
    """按配置返回实现 ``embed_documents`` / ``embed_query`` 的向量化对象。"""
    settings = settings or get_settings()
    provider = settings.embedding_provider.strip().lower()

    if provider == "fake":
        return FakeEmbeddings()
    if provider in {"local", "bge", "huggingface"}:
        return _local_embeddings(
            settings.embedding_model,
            settings.embedding_device,
            settings.embedding_float16,
        )
    raise ValueError(
        f"不支持的 embedding provider: {settings.embedding_provider!r}（可选 local / fake）"
    )


def clear_embedding_cache() -> None:
    """清空向量模型单例缓存（测试用）。"""
    _local_embeddings.cache_clear()
