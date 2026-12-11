"""确定性题量规划（FR-014 / FR-037）。

题量由内容长度和是否存在合格代码块决定，不交给 LLM：
- 自主练习：<1500 字 → 10 选择 + 3 论述；1500–4000 → 12 + 4；>4000 → 15 + 5；
- 章节考试：固定 20 选择 + 5 论述 + 1 代码 + 1 场景；
- 场景题固定 1 道；代码题仅当存在 ≥15 行代码块时出 1 道，否则静默跳过。
"""

from __future__ import annotations

from contexts.self_practice.domain.ports import QuestionCounts


def plan_question_counts(
    content_length: int,
    *,
    has_code_block: bool = False,
    chapter_exam: bool = False,
) -> QuestionCounts:
    """按内容长度/考试类型返回各题型题量。"""
    if chapter_exam:
        return QuestionCounts(
            indefinite=20,
            essay=5,
            code=1 if has_code_block else 0,
            scenario=1,
        )

    if content_length < 1500:
        indefinite, essay = 10, 3
    elif content_length <= 4000:
        indefinite, essay = 12, 4
    else:
        indefinite, essay = 15, 5

    return QuestionCounts(
        indefinite=indefinite,
        essay=essay,
        code=1 if has_code_block else 0,
        scenario=1,
    )


def distribute_counts(total: int, parts: int) -> list[int]:
    """把 ``total`` 尽量平均分给 ``parts`` 段，余数从前往后各加 1。"""
    if total <= 0 or parts <= 0:
        return [0] * max(parts, 0)
    base, remainder = divmod(total, parts)
    return [base + (1 if index < remainder else 0) for index in range(parts)]
