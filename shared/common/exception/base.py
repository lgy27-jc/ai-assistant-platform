"""应用异常体系。

所有业务异常都继承 `AppException`，携带统一错误码（见 `ErrorCode`）与 HTTP 状态码，
由 `api/handlers.py` 统一转换为响应信封。
`shared/common` 保持零外部依赖，因此这里只用整数表示 HTTP 状态码。
"""

from typing import Any

from shared.common.exception.codes import ErrorCode


class AppException(Exception):
    """应用异常基类。

    :param message: 面向用户的可理解提示；缺省使用子类的默认文案。
    :param code: 覆盖默认业务错误码（一般不需要）。
    :param details: 附加的结构化上下文，仅 debug 模式回传，便于排查。
    """

    default_code: int = ErrorCode.INTERNAL
    default_http_status: int = 500
    default_message: str = "系统繁忙，请稍后再试"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: int | None = None,
        details: Any = None,
    ) -> None:
        self.message = message or self.default_message
        self.code = int(self.default_code if code is None else code)
        self.http_status = self.default_http_status
        self.details = details
        super().__init__(self.message)

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


class BadRequestError(AppException):
    """请求参数不合法或业务前置条件不满足。"""

    default_code = ErrorCode.BAD_REQUEST
    default_http_status = 400
    default_message = "请求参数错误"


class UnauthorizedError(AppException):
    """未登录或凭证无效。"""

    default_code = ErrorCode.UNAUTHORIZED
    default_http_status = 401
    default_message = "请先登录"


class ForbiddenError(AppException):
    """已登录但无权限执行该操作。"""

    default_code = ErrorCode.FORBIDDEN
    default_http_status = 403
    default_message = "没有权限执行该操作"


class NotFoundError(AppException):
    """请求的资源不存在。"""

    default_code = ErrorCode.NOT_FOUND
    default_http_status = 404
    default_message = "资源不存在"


class ContentMissingError(NotFoundError):
    """视频内容 / 课件缺失（需求 11.2：提示教研补录）。"""

    default_code = ErrorCode.CONTENT_MISSING
    default_http_status = 404
    default_message = "内容缺失，请联系教研补录"


class ConflictError(AppException):
    """资源状态冲突。"""

    default_code = ErrorCode.CONFLICT
    default_http_status = 409
    default_message = "资源状态冲突"


class DuplicateSubmitError(ConflictError):
    """重复提交（例如同一练习二次提交）。"""

    default_code = ErrorCode.DUPLICATE_SUBMIT
    default_http_status = 409
    default_message = "该记录已提交，请勿重复提交"


class QuotaExceededError(AppException):
    """每日出题限额（FR-040）。"""

    default_code = ErrorCode.QUOTA_EXCEEDED
    default_http_status = 429
    default_message = "今日出题次数已达上限"


class InternalError(AppException):
    """未预期的内部错误，对外隐藏实现细节。"""

    default_code = ErrorCode.INTERNAL
    default_http_status = 500
    default_message = "系统繁忙，请稍后再试"


class LLMUnavailableError(AppException):
    """LLM 服务不可用或重试后仍失败（降级/转人工）。"""

    default_code = ErrorCode.LLM_UNAVAILABLE
    default_http_status = 503
    default_message = "智能服务暂时不可用，请稍后重试"


class ExternalServiceError(AppException):
    """外部系统（课程接口、VIP 上报等）不可用。"""

    default_code = ErrorCode.EXTERNAL_SERVICE
    default_http_status = 502
    default_message = "外部服务暂时不可用，请稍后重试"


# 兼容早期骨架里的 `*Exception` 命名，避免已按旧名编写的代码被破坏。
BadRequestException = BadRequestError
UnauthorizedException = UnauthorizedError
ForbiddenException = ForbiddenError
NotFoundException = NotFoundError
ConflictException = ConflictError
InternalException = InternalError
LLMUnavailableException = LLMUnavailableError
