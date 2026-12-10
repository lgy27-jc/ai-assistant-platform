"""应用异常基类及 6 个子类（空壳）。"""


class AppException(Exception):
    """应用异常基类。"""


class BadRequestException(AppException):
    ...


class UnauthorizedException(AppException):
    ...


class ForbiddenException(AppException):
    ...


class NotFoundException(AppException):
    ...


class ConflictException(AppException):
    ...


class InternalException(AppException):
    ...
