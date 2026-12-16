"""登录与当前管理员信息。"""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.config import get_settings
from app.errors import ok, unauthorized
from app.security import create_token, require_admin

router = APIRouter(tags=["认证"])
settings = get_settings()


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


@router.post("/login")
def login(payload: LoginRequest) -> dict:
    username_ok = hmac.compare_digest(payload.username, settings.username)
    password_ok = hmac.compare_digest(payload.password, settings.password)
    if not (username_ok and password_ok):
        raise unauthorized("账号或密码不正确")

    token_data = create_token(settings.username)
    return ok(
        {
            **token_data,
            "user": {"username": settings.username, "displayName": settings.username},
        }
    )


@router.get("/me")
def me(username: str = Depends(require_admin)) -> dict:
    return ok({"username": username, "displayName": username})
