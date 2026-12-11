"""统一错误码（业务码，不是 HTTP 状态码）。

约定：前三位与 HTTP 状态语义对齐，后两位为业务细分，便于前端按码分支。
新增错误码时同步更新 `docs/error-codes.md`。
"""

from enum import IntEnum


class ErrorCode(IntEnum):
    """对外错误码。"""

    SUCCESS = 0

    # ---- 客户端错误 ----
    BAD_REQUEST = 40000
    UNAUTHORIZED = 40100
    FORBIDDEN = 40300
    NOT_FOUND = 40400
    CONTENT_MISSING = 40410  # 视频内容/课件缺失，提示补录
    METHOD_NOT_ALLOWED = 40500
    CONFLICT = 40900  # generic 409；练习重复提交用 DUPLICATE_SUBMIT=40910
    DUPLICATE_SUBMIT = 40910  # 重复提交
    GRADING_PENDING = 40920  # 批改未完成/转人工
    UNPROCESSABLE = 42200
    QUOTA_EXCEEDED = 42900  # 每日出题限额

    # ---- 服务端错误 ----
    INTERNAL = 50000
    LLM_UNAVAILABLE = 50001
    EXTERNAL_SERVICE = 50200  # 外部课程系统/VIP 上报等
