"""Format checks shared by practice snapshot writes and submission reads."""

import re
import unicodedata

from contracts.practice import GradingRubric, Question, QuestionType, RubricItem

RUBRIC_VERSION = "equal-binary-v1"
SUBJECTIVE_TYPES = frozenset({QuestionType.ESSAY, QuestionType.SCENARIO})
_BLANK = re.compile(r"___\(([0-9]+)\)___")


def reference_points(reference: object) -> list[str]:
    values = [reference] if isinstance(reference, str) else reference
    if not isinstance(values, list) or not values or not all(
        isinstance(point, str) and point.strip() for point in values
    ):
        raise ValueError("主观题参考要点必须是非空文本")
    return [point.strip() for point in values]


def derive_rubric(reference: object) -> GradingRubric:
    points = reference_points(reference)
    identity = {" ".join(unicodedata.normalize("NFC", point).split()).casefold() for point in points}
    if len(identity) != len(points):
        raise ValueError("评分要点重复")
    return GradingRubric(
        version=RUBRIC_VERSION,
        items=[RubricItem(id=f"p{index}", criterion=point, weight=1)
               for index, point in enumerate(points, start=1)],
    )


def validate_question_reference(question: Question) -> None:
    reference = question.referenceAnswer
    if not question.stem.strip():
        raise ValueError("题干为空")
    if question.gradingRubric is not None:
        if question.type not in SUBJECTIVE_TYPES or question.gradingRubric != derive_rubric(reference):
            raise ValueError("评分表与保存的参考要点不一致")
    if question.type is QuestionType.INDEFINITE:
        labels = [option.label.strip().upper() for option in question.options]
        if not labels or len(set(labels)) != len(labels) or any(
            not option.label.strip() or not option.text.strip() for option in question.options
        ):
            raise ValueError("选择题选项非法")
        if not isinstance(reference, list) or not reference or not all(
            type(index) is int and 0 <= index < len(labels) for index in reference
        ) or len(set(reference)) != len(reference):
            raise ValueError("选择题参考下标非法")
    elif question.type is QuestionType.CODE:
        numbers = _BLANK.findall(question.code or "")
        if question.blanks < 1 or numbers != [str(n) for n in range(1, question.blanks + 1)]:
            raise ValueError("代码题占位编号与空数不一致")
        if not isinstance(reference, list) or len(reference) != question.blanks or not all(
            isinstance(point, str) and point.strip() for point in reference
        ):
            raise ValueError("代码题参考答案与空位不一致")
    else:
        reference_points(reference)
