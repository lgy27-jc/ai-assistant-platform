"""码帮主学院登录与身份校验：成功即成功，失败即失败，不使用模拟数据。

设计要点：

- 登录：`POST /educenter/member/login {mobile, password}` → `data.token`。
  上游 `success=false` 或非 20000 一律视为失败（含"暂时封号"等业务失败），
  直接抛 `UnauthorizedError`，不返回任何伪造身份。
- 身份校验：拿 token 反问 `GET /educenter/member/getMemberInfo`（token 请求头），
  从 `data.userInfo.id` 取真实用户 ID 作为 studentId。**不解析 JWT payload 当身份**：
  解析 payload 不验签、可伪造，反问上游才是可信的。
- 绝不回传上游的 `mobile` / `password`（MD5）等敏感字段，只暴露 id 与 nickname。
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from shared.common.exception import UnauthorizedError
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.http import HttpClient

LOGIN_PATH = "/educenter/member/login"
MEMBER_INFO_PATH = "/educenter/member/getMemberInfo"
_TOKEN_KEYS = ("token", "gj_token", "gjToken", "accessToken", "access_token")
_SUCCESS_CODE = 20000


@dataclass(frozen=True)
class MbzIdentity:
    """从码帮主校验得到的学员身份。"""

    studentId: str
    nickname: str = ""
    isVip: bool = False


def _unwrap(payload: Any) -> tuple[bool, int, Mapping[str, Any] | None]:
    if not isinstance(payload, Mapping):
        return False, -1, None
    data = payload.get("data")
    code = payload.get("code")
    success = payload.get("success")
    try:
        code_int = int(code) if code is not None else -1
    except (TypeError, ValueError):
        code_int = -1
    ok = success is True and code_int == _SUCCESS_CODE
    return ok, code_int, data if isinstance(data, Mapping) else None


def login(
    mobile: str,
    password: str,
    *,
    settings: Settings | None = None,
    client: HttpClient | None = None,
) -> str:
    """用码帮主账号密码登录，成功返回 token；失败抛 UnauthorizedError。"""
    settings = settings or get_settings()
    if not mobile.strip() or not password.strip():
        raise UnauthorizedError("请输入码帮主账号和密码")
    own = client is None
    http = client or HttpClient(
        settings.mbz_base_url,
        timeout=settings.course_api_timeout,
        retries=settings.course_api_retries,
        trust_env=False,  # 直连上游，规避开发机系统代理导致的 TLS 握手失败
    )
    try:
        payload = http.post_json(LOGIN_PATH, json_body={"mobile": mobile.strip(), "password": password})
    except Exception as exc:  # 上游不可达一律按登录失败处理，不降级为模拟数据
        raise UnauthorizedError("码帮主登录服务暂时不可用，请稍后重试") from exc
    finally:
        if own:
            http.close()
    ok, code, data = _unwrap(payload)
    token = ""
    if ok and data is not None:
        for key in _TOKEN_KEYS:
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                token = value.strip()
                break
    if not token:
        # 上游业务失败（含 code=20002 暂时封号）统一按登录失败处理。
        raise UnauthorizedError("码帮主登录失败，请检查账号密码或稍后重试", details={"code": code})
    return token


def verify_token(
    token: str,
    *,
    settings: Settings | None = None,
    client: HttpClient | None = None,
) -> MbzIdentity:
    """拿 token 反问码帮主校验身份，成功返回 MbzIdentity；失败抛 UnauthorizedError。"""
    settings = settings or get_settings()
    if not token.strip():
        raise UnauthorizedError("请先登录")
    own = client is None
    http = client or HttpClient(
        settings.mbz_base_url,
        timeout=settings.course_api_timeout,
        retries=settings.course_api_retries,
        trust_env=False,
    )
    try:
        payload = http.get_json(
            MEMBER_INFO_PATH, headers={settings.mbz_token_header: token.strip()}
        )
    except Exception as exc:
        raise UnauthorizedError("身份校验服务暂时不可用，请稍后重试") from exc
    finally:
        if own:
            http.close()
    ok, code, data = _unwrap(payload)
    info = (data or {}).get("userInfo") if data is not None else None
    if not ok or not isinstance(info, Mapping):
        raise UnauthorizedError("登录已失效，请重新登录", details={"code": code})
    user_id = str(info.get("id") or "").strip()
    if not user_id:
        raise UnauthorizedError("码帮主未返回有效用户身份")
    return MbzIdentity(
        studentId=user_id,
        nickname=str(info.get("nickname") or "").strip(),
        isVip=bool(info.get("isVip")),
    )
