"""判分结果的兜底与校验（纯函数）。

批改生产者拥有判分算法；练习侧只负责：
1. 漏答/空答补 0（主观题空答不调用模型）；
2. 校验题目分值、题号与满分；非法快照/题号错配按服务端错误中止，
   不静默改写（端口契约 §7.5 / Z04）；
3. ``needsManualReview=True`` 时把分数置空、``isCorrect`` 置 False；
4. 端口返回空分却未标复核时，统一按 ``failed`` 处理，不能当作答对。
"""

from __future__ import annotations

import math

from contracts.practice import GradeResult, Question
from shared.common.exception import InternalError

_SCORE_EPSILON = 0.011


def validate_question_points(question: Question) -> None:
    """题目分值必须为正的有限数；非法快照按服务端错误中止。"""
    points = float(question.points)
    if not math.isfinite(points) or points <= 0:
        raise InternalError(f"题目分值非法：{question.id}")


def blank_grade(question: Question, feedback: str = "未作答") -> GradeResult:
    """整题漏答/主观题空答：0 分，不调用 LLM。"""
    return GradeResult(
        questionId=question.id,
        isCorrect=False,
        score=0.0,
        maxScore=round(float(question.points), 2),
        feedback=feedback,
    )


def manual_grade(
    question: Question,
    feedback: str = "批改异常，已转人工复核",
) -> GradeResult:
    """批改失败/超时：转人工，分数留空，不阻塞其他题。"""
    return GradeResult(
        questionId=question.id,
        isCorrect=False,
        score=None,
        maxScore=round(float(question.points), 2),
        feedback=feedback,
        needsManualReview=True,
    )


def normalize_grade_result(result: GradeResult, question: Question) -> GradeResult:
    """校验并归一化批改结果；非法结果直接中止，不静默改分。"""
    validate_question_points(question)
    max_score = round(float(question.points), 2)

    # 题号错配说明批改生产者把另一题的结果写到了当前题，必须中止。
    if result.questionId != question.id:
        raise InternalError(
            f"批改结果题号不匹配：expected={question.id} actual={result.questionId}"
        )
    if not math.isfinite(float(result.maxScore)):
        raise InternalError(f"批改结果满分为非有限数：{question.id}")
    if abs(float(result.maxScore) - max_score) > _SCORE_EPSILON:
        raise InternalError(
            f"批改结果满分与题目分值不一致：expected={max_score} "
            f"actual={result.maxScore} question={question.id}"
        )
    if result.score is not None:
        score = float(result.score)
        if not math.isfinite(score):
            raise InternalError(f"批改结果得分为非有限数：{question.id}")
        if score < 0 or score > max_score:
            raise InternalError(
                f"批改结果得分越界：score={score} maxScore={max_score} "
                f"question={question.id}"
            )

    updates: dict[str, object] = {}
    if abs(float(result.maxScore) - max_score) > 1e-9:
        updates["maxScore"] = max_score

    if result.needsManualReview:
        updates["isCorrect"] = False
        updates["score"] = None
        if not (result.feedback or "").strip():
            updates["feedback"] = "批改异常，已转人工复核"
    elif result.score is None:
        # 端口异常返回空分却未标复核：统一落 failed，不能当作答对。
        updates["isCorrect"] = False
        if not (result.feedback or "").strip():
            updates["feedback"] = "批改结果异常，已记录"
    elif not (result.feedback or "").strip():
        updates["feedback"] = "正确" if result.isCorrect else "需改进"

    if updates:
        return result.model_copy(update=updates)
    return result
