"""FastAPI 身份依赖：从请求头解析码帮主 token 并校验 studentId 一致性。

这是跨上下文公共能力（练习 / 学情 / 助教共用），放在 shared 由组长维护。
各领域只 re-export，不包装 wrapper——否则 ``dependency_overrides[get_identity]``
的 key 会变成新函数对象，导致测试覆写静默失效。
"""
from __future__ import annotations

from fastapi import Header

from shared.common.exception import ForbiddenError, UnauthorizedError
from shared.infrastructure.auth.mbz_identity import MbzIdentity, verify_token
from shared.infrastructure.dependencies import AppSettings


def bearer_token(authorization: str | None, token_header: str | None) -> str:
    """从 Authorization: Bearer 或 token 请求头取凭证（与 /auth/me 一致）。"""
    value = (token_header or "").strip()
    if not value and authorization:
        parts = authorization.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            value = parts[1].strip()
        elif len(parts) == 1:
            value = parts[0].strip()
    if not value:
        raise UnauthorizedError("缺少登录凭证")
    return value


# 练习侧历史引用的是 _bearer_token；保留别名避免破坏现有 import。
_bearer_token = bearer_token


def get_identity(
    settings: AppSettings,
    authorization: str | None = Header(default=None),
    token: str | None = Header(default=None, alias="token"),
) -> MbzIdentity:
    """解析请求头里的码帮主 token，反问上游得到可信 studentId。

    失败抛 ``UnauthorizedError``（401/40100）；不使用 JWT payload 当身份。
    """
    credential = bearer_token(authorization, token)
    return verify_token(credential, settings=settings)


def resolve_student_id(identity: MbzIdentity, claimed: str | None) -> str:
    """以 token 身份为准；客户端同时传了不同的 studentId 时拒绝。"""
    value = (claimed or "").strip()
    if value and value != identity.studentId:
        raise ForbiddenError("身份与登录凭证不一致")
    return identity.studentId
