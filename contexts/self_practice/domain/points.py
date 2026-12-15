"""100 分制整数分值分配（练习侧策略）。

出题生产者只负责题量和内容，``Question.points`` 填 0；
练习编排者在落库前调用本函数，按题型权重把整数分值写回每道题：

- 总分取配置的整数（默认 100）；
- 题型权重先按实际出现的题型归一化；
- 题型小计用最大余数法取整，保证各题型权重尽量贴近且总和精确等于 total；
- 题型内各题均分小计，余数从前往后每题 +1，保证每题分值为正整数。
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from fractions import Fraction

from contracts.practice import Question
from shared.common.util.scoring import DEFAULT_SCORE_WEIGHTS


def _allocate_integer_pools(
    counts: Mapping[str, int],
    *,
    total: int,
    weights: Mapping[str, float],
) -> dict[str, int]:
    """按题型权重把整数总分分配到各题型，返回 ``{题型: 题型小计}``。"""
    unknown = set(counts) - set(weights)
    if unknown:
        raise ValueError(f"未知题型：{sorted(unknown)}")

    present = {
        name: Fraction(str(float(weight)))
        for name, weight in weights.items()
        if counts.get(name, 0) > 0
    }
    if not present:
        return {}
    total_weight = sum(present.values())
    if total_weight <= 0:
        raise ValueError("题型权重之和必须大于 0")

    raw = {name: total * weight / total_weight for name, weight in present.items()}
    pools = {name: int(value) for name, value in raw.items()}
    left = total - sum(pools.values())
    # 最大余数法；余数相同按权重表中题型顺序稳定排序。
    order = sorted(present, key=lambda name: -(raw[name] - pools[name]))
    for name in order[:left]:
        pools[name] += 1
    return pools


def _allocate_points(
    question_types: Sequence[str],
    *,
    total: int,
    weights: Mapping[str, float],
) -> list[float]:
    counts: dict[str, int] = {}
    for question_type in question_types:
        counts[question_type] = counts.get(question_type, 0) + 1

    pools = _allocate_integer_pools(counts, total=total, weights=weights)
    per_type: dict[str, list[float]] = {}
    for name, pool in pools.items():
        count = counts[name]
        base, remainder = divmod(pool, count)
        if base < 1:
            raise ValueError(f"总分不足以给题型 {name} 的每道题分配正整数分值")
        values = [base + 1] * remainder + [base] * (count - remainder)
        per_type[name] = [float(value) for value in values]

    cursor = {name: 0 for name in per_type}
    result: list[float] = []
    for question_type in question_types:
        points = per_type[question_type][cursor[question_type]]
        cursor[question_type] += 1
        result.append(points)
    return result


def assign_points(
    questions: Sequence[Question],
    *,
    total: float = 100.0,
    weights: Mapping[str, float] | None = None,
) -> Sequence[Question]:
    """按题型权重给每道题赋整数分；题型缺失时权重自动重分配，总分仍为 ``total``。"""
    if not questions:
        return questions
    if not math.isfinite(total) or total <= 0:
        raise ValueError("total 必须为正数")
    if abs(total - round(total)) > 1e-9:
        raise ValueError("total 必须为整数，才能保证每题分值为整数")
    total_int = int(round(total))

    points = _allocate_points(
        [question.type.value for question in questions],
        total=total_int,
        weights=weights or DEFAULT_SCORE_WEIGHTS,
    )
    for question, value in zip(questions, points, strict=True):
        question.points = value
    return questions


def total_points(questions: Sequence[Question]) -> float:
    """整卷满分（正常情况下应等于 settings.total_score）。"""
    return round(sum(float(question.points) for question in questions), 2)
