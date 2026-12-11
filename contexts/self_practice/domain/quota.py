"""每日出题限额（FR-040）。

普通练习每日 2 次、章节考试每日 1 次，二者独立；按中国时区自然日计数。
编排层必须先校验配额再调用出题端口，超限时不消耗 LLM token。
"""

from __future__ import annotations

from shared.common.exception import QuotaExceededError

SESSION_LABELS = {
    "practice": "练习",
    "chapter_exam": "章节考试",
}


def ensure_daily_quota(*, used: int, limit: int, session_type: str) -> None:
    """``used`` 已达 ``limit`` 时抛 ``QuotaExceededError``（HTTP 429）。"""
    if limit <= 0:
        return
    if used >= limit:
        label = SESSION_LABELS.get(session_type, "出题")
        raise QuotaExceededError(f"今日{label}次数已用完（{used}/{limit}），明天再来吧")
