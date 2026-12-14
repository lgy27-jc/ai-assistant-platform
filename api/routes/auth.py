"""码帮主学院登录：真实校验，成功即成功、失败即失败。

- `POST /api/v1/auth/login`：账号密码 → 码帮主登录；失败 401/40100。
- `GET  /api/v1/auth/me`：token → 反问码帮主校验身份；失败 401/40100。

只返回 studentId（码帮主用户 id）与 nickname，绝不回传 mobile/password。
"""
from __future__ import annotations

from fastapi import APIRouter, Header
from pydantic import BaseModel, Field

from shared.common.exception import UnauthorizedError
from shared.infrastructure.auth.mbz_identity import login, verify_token
from shared.infrastructure.config import get_settings
from shared.infrastructure.web.response import ApiResponse, ok

router = APIRouter()


class LoginRequest(BaseModel):
    mobile: str = Field(min_length=1, max_length=32, description="码帮主账号（手机号）")
    password: str = Field(min_length=1, max_length=128, description="码帮主密码")


class LoginData(BaseModel):
    token: str
    studentId: str
    nickname: str = ""


class IdentityData(BaseModel):
    studentId: str
    nickname: str = ""


def _bearer(authorization: str | None, token_header: str | None) -> str:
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


@router.post("/auth/login", response_model=ApiResponse[LoginData], summary="码帮主学院登录")
def auth_login(payload: LoginRequest) -> dict:
    settings = get_settings()
    token = login(payload.mobile, payload.password, settings=settings)
    identity = verify_token(token, settings=settings)
    return ok(
        LoginData(
            token=token,
            studentId=identity.studentId,
            nickname=identity.nickname,
        ).model_dump()
    ).model_dump()


@router.get("/auth/me", response_model=ApiResponse[IdentityData], summary="校验登录凭证")
def auth_me(
    authorization: str | None = Header(default=None),
    token: str | None = Header(default=None, alias="token"),
) -> dict:
    settings = get_settings()
    credential = _bearer(authorization, token)
    identity = verify_token(credential, settings=settings)
    return ok(
        IdentityData(studentId=identity.studentId, nickname=identity.nickname).model_dump()
    ).model_dump()
