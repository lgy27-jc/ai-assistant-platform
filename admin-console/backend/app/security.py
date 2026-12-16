"""单管理员认证：环境变量账号 + HMAC-SHA256 签名的 JWT 风格令牌。

不引入额外依赖（PyJWT 未安装），令牌为标准 HS256 JWT 结构，
前端只需按 Bearer 方式携带。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from fastapi import Header

from app.config import get_settings
from app.errors import unauthorized

settings = get_settings()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _sign(signing_input: bytes) -> bytes:
    return hmac.new(
        settings.token_secret.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()


def create_token(username: str) -> dict[str, Any]:
    now = int(time.time())
    expires_in = settings.token_ttl_minutes * 60
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {"sub": username, "iat": now, "exp": now + expires_in}
    header_part = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_part = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    signature = _b64url_encode(_sign(signing_input))
    return {
        "token": f"{header_part}.{payload_part}.{signature}",
        "tokenType": "Bearer",
        "expiresIn": expires_in,
    }


def decode_token(token: str) -> dict[str, Any]:
    try:
        header_part, payload_part, signature_part = token.split(".")
    except ValueError as exc:
        raise unauthorized("令牌格式不正确") from exc

    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    expected = _b64url_encode(_sign(signing_input))
    if not hmac.compare_digest(expected, signature_part):
        raise unauthorized("令牌签名无效")

    try:
        payload = json.loads(_b64url_decode(payload_part))
    except Exception as exc:  # noqa: BLE001
        raise unauthorized("令牌内容无效") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise unauthorized("登录已过期，请重新登录")
    if payload.get("sub") != settings.username:
        raise unauthorized("账号不存在或已变更")
    return payload


def require_admin(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise unauthorized("请先登录")
    token = authorization[7:].strip()
    payload = decode_token(token)
    return str(payload["sub"])
