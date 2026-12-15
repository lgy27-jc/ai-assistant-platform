"""售前 FAQ 的 Markdown 读取、关键词检索和 Milvus 稠密检索。"""

import hashlib
import re
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from contexts.sales_assistant.domain.models import FaqEntry
from contexts.sales_assistant.infrastructure.catalog import DATA_DIR
from contexts.sales_assistant.telemetry import outcomes
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.observability.logging import get_logger
from shared.infrastructure.vectorstore import collection_exists, search_similar

logger = get_logger(__name__)
_QA = re.compile(
    r"^Q[：:]\s*(?P<question>[^\n]+)\s*\nA[：:]\s*(?P<answer>.*?)(?=^Q[：:]|\Z)", re.M | re.S
)
_FILLERS = re.compile(
    r"请问|咨询|你们|咱们|我想|了解|可以|能不能|能否|是否|怎么(?:办)?|如何|什么|哪些|哪个|多少|"
    r"课程|学习|政策|有没有|有哪些|提供|申请|能帮忙"
)
# 不能用「报名流程」回答「报名后能否退费」等附带具体条件的问题。
_SPECIFIC = re.compile(
    r"退款|退费|退钱|退课|退学费|发票|报销|有效期|到期|开班|开课|材料|证件|证书|学历|"
    r"免费|分期|优惠|折扣|报名费|补贴|合同|包就业|薪资|就业率|工资|月薪"
)


def _terms(text: str) -> set[str]:
    text = re.sub(r"自己学|独立学习", "自学", text)
    text = re.sub(r"没有基础|没基础|0基础", "零基础", text)
    text = re.sub(r"费用|收费|多少钱|价格", "学费", text)
    text = re.sub(r"学多久|学多长时间", "学习周期", text)
    text = re.sub(r"入学|报读", "报名", text)
    text = _FILLERS.sub(" ", text)
    latin = set(re.findall(r"[a-z][a-z0-9]*", text.lower()))
    chinese = re.findall(r"[\u3400-\u9fff]+", text)
    return latin | {part[i : i + 2] for part in chinese for i in range(len(part) - 1)}


def _relevant(query: str, entries: tuple[FaqEntry, ...]) -> tuple[FaqEntry, ...]:
    """优先匹配 FAQ 问题。只在问题不匹配时查答案，避免误引顺带提及的内容。"""
    terms = _terms(query)
    required = _SPECIFIC.findall(query)
    questions: list[tuple[int, FaqEntry]] = []
    answers: list[tuple[int, FaqEntry]] = []
    for entry in entries:
        if not all(word in entry.question or word in entry.answer for word in required):
            continue
        matches = terms & _terms(entry.question)
        if matches:
            questions.append((len(matches), entry))
        elif matches := terms & _terms(entry.answer):
            answers.append((len(matches), entry))
    # 相同命中数保留原召回次序。
    return tuple(item for _, item in sorted(questions or answers, key=lambda pair: -pair[0]))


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


def _retrieve(source: str, fetch: Callable[[], tuple[FaqEntry, ...]]) -> tuple[FaqEntry, ...]:
    """故障重试一次，连续失败计数只采纳最终结果。空结果是正常查询。"""
    for attempt in (1, 2):
        try:
            entries = fetch()
            break
        except Exception as exc:
            logger.warning(
                "sales FAQ lookup failed",
                source=source,
                attempt=attempt,
                error_type=type(exc).__name__,
            )
            if attempt == 2:
                outcomes.record(source, False)
                raise ExternalServiceError("暂时无法核实售前资料") from None
    outcomes.record(source, True)
    if not entries:
        logger.info("sales FAQ no match", source=source)
    return entries


class MarkdownFaq:
    """本地默认模式，使用仓库 FAQ 的问题和答案关键词。"""

    def search(self, query: str) -> tuple[FaqEntry, ...]:
        return _retrieve("sales_faq_file", lambda: _relevant(query, load_faq())[:3])


class DenseFaq:
    def __init__(self, settings: Settings):
        self.settings = settings

    def search(self, query: str) -> tuple[FaqEntry, ...]:
        return _retrieve("sales_faq_dense", lambda: self._search(query))

    def _search(self, query: str) -> tuple[FaqEntry, ...]:
        name = self.settings.faq_collection
        hits = search_similar(
            name,
            query,
            settings=self.settings,
            top_k=self.settings.retrieval_top_k,
            score_threshold=self.settings.faq_score_threshold,
        )
        # 共享检索把未建集合也返回为空。只在无结果时复核，以免把缺索引误报为政策未收录。
        if not hits and not collection_exists(name, settings=self.settings):
            raise ExternalServiceError("售前 FAQ 索引尚未发布")
        entries = tuple(FaqEntry.model_validate(hit["metadata"]) for hit in hits)
        return _relevant(query, entries)
