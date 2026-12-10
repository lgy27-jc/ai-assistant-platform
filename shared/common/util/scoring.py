"""固定 100 分制的分值分配（组长统一策略）。

需求只规定题量与 `totalScore/fullScore`，没有给每题权重。团队统一采用：

- 总分固定 **100**；
- 题型权重：选择 40% / 论述 40% / 代码 10% / 场景 10%；
- 某题型缺省（例如无代码块跳过 code）时，权重在**实际出现的题型**间按比例重分配，保证总分仍为 100；
- 每题按「分」四舍五入到 0.01，题型内最后一题吸收余数，保证题型小计精确、总和 100。

出题侧不需要算分；练习编排者在落库前调用 `allocate_points_for_types` 赋值到
`Question.points`，批改侧按该分值给 `GradeResult.maxScore`。
"""

from collections.abc import Mapping, Sequence

DEFAULT_SCORE_WEIGHTS: dict[str, float] = {
    "indefinite": 0.4,
    "essay": 0.4,
    "code": 0.1,
    "scenario": 0.1,
}


def _present_weights(
    counts: Mapping[str, int], weights: Mapping[str, float]
) -> dict[str, float]:
    unknown = set(counts) - set(weights)
    if unknown:
        raise ValueError(f"未知题型：{sorted(unknown)}")
    present = {name: weight for name, weight in weights.items() if counts.get(name, 0) > 0}
    if not present:
        return {}
    total_weight = sum(present.values())
    if total_weight <= 0:
        raise ValueError("题型权重之和必须大于 0")
    # 归一化：缺题型时把它的权重按比例分给实际出现的题型
    return {name: weight / total_weight for name, weight in present.items()}


def allocate_points(
    counts: Mapping[str, int],
    *,
    total: float = 100.0,
    weights: Mapping[str, float] | None = None,
) -> dict[str, list[float]]:
    """按题型数量分配分值，返回 `{题型: [每题分值, ...]}`，总和精确等于 `total`。"""
    if total <= 0:
        raise ValueError("total 必须为正数")
    effective = _present_weights(counts, weights or DEFAULT_SCORE_WEIGHTS)
    if not effective:
        return {}

    total_cents = int(round(total * 100))
    pools: dict[str, int] = {
        name: int(round(total_cents * weight)) for name, weight in effective.items()
    }
    # round 可能产生 ±1 分误差，统一由最后一个题型吸收
    last_type = list(effective)[-1]
    pools[last_type] += total_cents - sum(pools.values())

    result: dict[str, list[float]] = {}
    for name, pool_cents in pools.items():
        count = int(counts.get(name, 0))
        if count <= 0:
            continue
        base, remainder = divmod(pool_cents, count)
        points = [base] * count
        points[-1] += remainder
        result[name] = [value / 100 for value in points]
    return result


def allocate_points_for_types(
    question_types: Sequence[str],
    *,
    total: float = 100.0,
    weights: Mapping[str, float] | None = None,
) -> list[float]:
    """按题目顺序返回每题分值；与 `question_types` 一一对应。"""
    counts: dict[str, int] = {}
    for question_type in question_types:
        counts[question_type] = counts.get(question_type, 0) + 1

    allocated = allocate_points(counts, total=total, weights=weights)
    cursor = {name: 0 for name in allocated}
    result: list[float] = []
    for question_type in question_types:
        points = allocated[question_type][cursor[question_type]]
        cursor[question_type] += 1
        result.append(points)
    return result
