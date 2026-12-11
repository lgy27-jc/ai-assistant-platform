"""作答格式归一与校验（纯函数）。

前后端约定的答案格式（docs/api-contract.md §0.4 / §4.3）：
- indefinite：0 基下标数组，升序去重；
- essay / scenario：字符串；
- code：字符串数组，长度等于空位数；漏某一空时补空字符串。

整题漏答由编排层补空值，主观题漏答不调用模型（见 zhihao-grading-integration.md）。
"""

from __future__ import annotations

from typing import Any

from contexts.self_practice.domain.ports import QuestionType
from shared.common.exception import BadRequestError


def coerce_question_type(value: QuestionType | str) -> QuestionType:
    """把字符串/枚举统一成 ``QuestionType``；未知题型抛 40000。"""
    if isinstance(value, QuestionType):
        return value
    try:
        return QuestionType(str(value))
    except ValueError as exc:
        raise BadRequestError(f"未知题型：{value}") from exc


def empty_answer(question_type: QuestionType | str, *, blanks: int = 0) -> Any:
    """返回某题型的空作答（整题漏答时使用）。"""
    qtype = coerce_question_type(question_type)
    if qtype is QuestionType.INDEFINITE:
        return []
    if qtype is QuestionType.CODE:
        return [""] * max(int(blanks), 0)
    return ""


def normalize_answer(
    question_type: QuestionType | str,
    raw: Any,
    *,
    option_count: int = 0,
    blanks: int = 0,
) -> Any:
    """按题型校验并归一化作答；不合法抛 40000。"""
    qtype = coerce_question_type(question_type)

    if qtype is QuestionType.INDEFINITE:
        if raw is None:
            return []
        if not isinstance(raw, (list, tuple)):
            raise BadRequestError("选择题答案必须是下标数组")
        selected: set[int] = set()
        for item in raw:
            # bool 是 int 的子类，但 true/false 不是合法下标。
            if isinstance(item, bool) or not isinstance(item, int):
                raise BadRequestError("选择题答案必须是整数下标")
            if item < 0 or item >= option_count:
                raise BadRequestError("选择题答案下标越界")
            selected.add(item)
        return sorted(selected)

    if qtype is QuestionType.CODE:
        if raw is None:
            return [""] * max(int(blanks), 0)
        if not isinstance(raw, (list, tuple)):
            raise BadRequestError("代码填空答案必须是字符串数组")
        values: list[str] = []
        for item in raw:
            if item is None:
                values.append("")
            elif isinstance(item, str):
                values.append(item)
            else:
                raise BadRequestError("代码填空答案必须是字符串")
        if len(values) > blanks:
            raise BadRequestError("代码填空答案数量超过空位数")
        values.extend([""] * (max(int(blanks), 0) - len(values)))
        return values

    if raw is None:
        return ""
    if not isinstance(raw, str):
        raise BadRequestError("主观题答案必须是字符串")
    return raw


def is_blank_answer(question_type: QuestionType | str, answer: Any) -> bool:
    """判断归一化后的作答是否为空（主观题空答不调用 LLM）。"""
    qtype = coerce_question_type(question_type)
    if qtype is QuestionType.INDEFINITE:
        return not answer
    if qtype is QuestionType.CODE:
        return all(not str(value).strip() for value in (answer or []))
    return not str(answer or "").strip()
