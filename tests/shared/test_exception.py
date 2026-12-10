"""异常体系单测。"""

import pytest

from shared.common.exception import (
    AppException,
    BadRequestError,
    ForbiddenError,
    InternalError,
    LLMUnavailableError,
    NotFoundError,
    UnauthorizedError,
)
from shared.common.exception.codes import ErrorCode


@pytest.mark.parametrize(
    "exc_type, code, status",
    [
        (BadRequestError, ErrorCode.BAD_REQUEST, 400),
        (UnauthorizedError, ErrorCode.UNAUTHORIZED, 401),
        (ForbiddenError, ErrorCode.FORBIDDEN, 403),
        (NotFoundError, ErrorCode.NOT_FOUND, 404),
        (InternalError, ErrorCode.INTERNAL, 500),
        (LLMUnavailableError, ErrorCode.LLM_UNAVAILABLE, 503),
    ],
)
def test_default_code_and_status(exc_type, code, status):
    exc = exc_type()
    assert exc.code == int(code)
    assert exc.http_status == status
    assert exc.message == exc_type.default_message
    assert str(exc) == f"[{int(code)}] {exc_type.default_message}"


def test_custom_message_code_and_details():
    exc = BadRequestError("视频内容缺失", code=40042, details={"videoId": "v1"})
    assert exc.message == "视频内容缺失"
    assert exc.code == 40042
    assert exc.details == {"videoId": "v1"}


def test_legacy_aliases_are_same_classes():
    from shared.common.exception import BadRequestException, InternalException

    assert isinstance(BadRequestException(), AppException)
    assert BadRequestException is BadRequestError
    assert InternalException is InternalError
