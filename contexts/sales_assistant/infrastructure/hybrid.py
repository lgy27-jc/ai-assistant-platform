"""保留方案，未接入接口。独立验证售前 FAQ 的 BM25、RRF 与本地精排。"""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence

from contexts.sales_assistant.domain.models import FaqEntry


def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-z0-9]+|[\u3400-\u9fff]", text.lower())


def bm25(query: str, entries: Sequence[FaqEntry], *, limit: int = 5) -> list[int]:
    """保留方案，未接入接口。稀疏召回返回条目下标。"""
    corpus = [_tokens(f"{entry.question} {entry.answer}") for entry in entries]
    if not corpus:
        return []
    document_frequency = Counter(term for doc in corpus for term in set(doc))
    average_length = sum(map(len, corpus)) / len(corpus) or 1
    queries = set(_tokens(query))
    results = []
    for index, doc in enumerate(corpus):
        k = 1.2 * (0.25 + 0.75 * len(doc) / average_length)
        frequency = Counter(doc)
        score = sum(
            math.log1p(
                (len(corpus) - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5)
            )
            * frequency[term]
            * 2.2
            / (frequency[term] + k)
            for term in queries.intersection(frequency)
        )
        if score:
            results.append((index, score))
    return [index for index, _ in sorted(results, key=lambda item: (-item[1], item[0]))[:limit]]


def reciprocal_rank_fusion(*rankings: Sequence[int], k: int = 60) -> list[int]:
    """保留方案，未接入接口。按相同 FAQ 条目标识合并各路排名。"""
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for rank, index in enumerate(dict.fromkeys(ranking), 1):
            scores[index] += 1 / (k + rank)
    return sorted(scores, key=lambda index: (-scores[index], index))


def rerank(
    query: str,
    entries: Sequence[FaqEntry],
    score: Callable[[str, list[str]], Sequence[float]],
    *,
    limit: int = 5,
) -> list[FaqEntry]:
    """保留方案，未接入接口。对合并后的候选问答进行精排。"""
    if not entries:
        return []
    scores = score(query, [f"{entry.question}\n{entry.answer}" for entry in entries])
    ranked = sorted(zip(entries, scores, strict=True), key=lambda row: row[1], reverse=True)
    return [entry for entry, _ in ranked[:limit]]


class LocalReranker:
    """保留方案，未接入接口。调用者提供已下载的 bge-reranker-base 权重目录。"""

    def __init__(self, model: str):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.tokenizer = AutoTokenizer.from_pretrained(model, local_files_only=True)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model, local_files_only=True
        ).eval()

    def __call__(self, query: str, documents: list[str]) -> list[float]:
        import torch

        inputs = self.tokenizer(
            [[query, doc] for doc in documents],
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="pt",
        )
        with torch.inference_mode():
            return self.model(**inputs).logits.flatten().float().tolist()
