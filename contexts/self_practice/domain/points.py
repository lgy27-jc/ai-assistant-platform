"""100 分制分值分配（shared 统一策略在练习侧的应用）。

出题生产者只负责题量和内容，``Question.points`` 填 0；
练习编排者在落库前调用本函数，把 shared 分配器给出的分值写回每道题。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from contexts.self_practice.domain.ports import Question
from shared.common.util.scoring import allocate_points_for_types


def assign_points(
    questions: Sequence[Question],
    *,
    total: float = 100.0,
    weights: Mapping[str, float] | None = None,
) -> Sequence[Question]:
    """按题型权重给每道题赋分；题型缺失时权重自动重分配，总分仍为 ``total``。"""
    if not questions:
        return questions

    points = allocate_points_for_types(
        [question.type.value for question in questions],
        total=total,
        weights=weights,
    )
    for question, value in zip(questions, points, strict=True):
        question.points = round(float(value), 2)
    return questions


def total_points(questions: Sequence[Question]) -> float:
    """整卷满分（正常情况下应等于 settings.total_score）。"""
    return round(sum(float(question.points) for question in questions), 2)
