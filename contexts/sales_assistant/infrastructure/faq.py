"""售前 FAQ 的 Markdown 读取、本地演示检索和 Milvus 稠密检索。"""

import hashlib
import re
from functools import lru_cache
from pathlib import Path

from contexts.sales_assistant.domain.models import FaqEntry
from contexts.sales_assistant.infrastructure.catalog import DATA_DIR
from contexts.sales_assistant.infrastructure.hybrid import bm25
from contexts.sales_assistant.telemetry import outcomes
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.vectorstore import search_similar

logger = get_logger(__name__)
_QA = re.compile(
    r"^Q[：:]\s*(?P<question>[^\n]+)\s*\nA[：:]\s*(?P<answer>.*?)(?=^Q[：:]|\Z)", re.M | re.S
)


def _terms(text: str) -> set[str]:
    latin = set(re.findall(r"[a-z0-9]+", text.lower()))
    chinese = re.findall(r"[\u3400-\u9fff]+", text)
    return latin | {part[i : i + 2] for part in chinese for i in range(len(part) - 1)}


def parse_faq(markdown: str) -> tuple[FaqEntry, ...]:
    version = hashlib.sha256(markdown.encode()).hexdigest()[:12]
    parts = re.split(r"^##\s+(.+?)\s*\n", markdown, flags=re.M)
    entries = tuple(
        FaqEntry(
            question=match["question"].strip(),
            answer=match["answer"].strip(),
            title=title.strip(),
            version=version,
        )
        for title, section in zip(parts[1::2], parts[2::2], strict=True)
        for match in _QA.finditer(section)
        if match["answer"].strip()
    )
    if not entries:
        raise ValueError("未读取到售前 FAQ 问答对")
    return entries


@lru_cache(maxsize=8)
def load_faq(path: Path = DATA_DIR / "faq.md") -> tuple[FaqEntry, ...]:
    return parse_faq(path.read_text(encoding="utf-8"))


class MarkdownFaq:
    """离线 SQLite 演示，直接使用仓库真实 FAQ。线上应选择 DenseFaq。"""

    def search(self, query: str) -> tuple[FaqEntry, ...]:
        try:
            entries = load_faq()
        except (OSError, ValueError) as exc:
            outcomes.record("sales_faq_file", False)
            raise ExternalServiceError("暂时无法核实售前资料") from exc
        query_terms = _terms(query)
        candidates = tuple(
            entry
            for entry in entries
            if query_terms.intersection(_terms(f"{entry.question} {entry.answer}"))
        )
        ranked = tuple(candidates[index] for index in bm25(query, candidates, limit=3))
        outcomes.record("sales_faq_file", True)
        if not ranked:
            logger.info("sales FAQ no match", source="markdown")
        return ranked


class DenseFaq:
    def __init__(self, settings: Settings):
        self.settings = settings

    def search(self, query: str) -> tuple[FaqEntry, ...]:
        try:
            hits = search_similar(
                self.settings.faq_collection,
                query,
                settings=self.settings,
                top_k=self.settings.retrieval_top_k,
                score_threshold=self.settings.faq_score_threshold,
            )
            result = tuple(FaqEntry.model_validate(hit["metadata"]) for hit in hits)
        except Exception as exc:
            outcomes.record("sales_faq_dense", False)
            logger.warning("sales FAQ retrieval unavailable", error_type=type(exc).__name__)
            raise ExternalServiceError("暂时无法核实售前资料") from None
        outcomes.record("sales_faq_dense", True)
        if not result:
            logger.info("sales FAQ no match", source="dense")
        return result
