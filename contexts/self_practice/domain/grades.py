"""判分结果的兜底与校验（纯函数）。

批改生产者拥有判分算法；练习侧只负责：
1. 漏答/空答补 0（主观题空答不调用模型）；
2. 校验 ``maxScore == Question.points``，不一致时落日志并纠正；
3. ``needsManualReview=True`` 时把分数置空、``isCorrect`` 置 False（端口契约 §7.5）。
"""

from __future__ import annotations

import logging

from contexts.self_practice.domain.ports import GradeResult, Question

logger = logging.getLogger(__name__)

_SCORE_EPSILON = 0.011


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
    """校验并修正批改结果，保证落库数据与题目分值一致。"""
    max_score = round(float(question.points), 2)
    updates: dict[str, object] = {}

    if result.questionId != question.id:
        updates["questionId"] = question.id

    if abs(float(result.maxScore) - max_score) > _SCORE_EPSILON:
        logger.warning(
            "grading maxScore mismatch: practiceId=%s questionId=%s expected=%s got=%s",
            question.id.rsplit("-", 1)[0],
            question.id,
            max_score,
            result.maxScore,
        )
        updates["maxScore"] = max_score

    if result.needsManualReview:
        updates["isCorrect"] = False
        updates["score"] = None
    elif result.score is not None:
        score = max(0.0, min(float(result.score), max_score))
        if abs(score - float(result.score)) > 1e-9:
            updates["score"] = round(score, 2)

    if not updates:
        updates = {}

    if (result.feedback or "").strip() == "" and not result.needsManualReview:
        updates["feedback"] = "正确" if result.isCorrect else "需改进"

    if updates:
        return result.model_copy(update=updates)
    return result
