"""码帮主登录与身份校验：真实语义，MockTransport 不触网。"""

import httpx
import pytest
from fastapi.testclient import TestClient

import api.routes.auth as auth_routes
from api.main import create_app
from shared.common.exception import UnauthorizedError
from shared.infrastructure.auth.mbz_identity import login, verify_token
from shared.infrastructure.config import get_settings
from shared.infrastructure.http import HttpClient

BASE = "https://www.mbz-edu.cn"
TOKEN = "header.payload.signature"


def _login_client(success: bool, code: int, token: str | None, *, raise_exc: bool = False):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/educenter/member/login"
        if raise_exc:
            raise httpx.ConnectError("down")
        return httpx.Response(
            200,
            json={"success": success, "code": code, "data": {"token": token} if token else {}},
        )

    return HttpClient(BASE, transport=httpx.MockTransport(handler))


def _info_client(*, success: bool = True, code: int = 20000, with_user: bool = True):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/educenter/member/getMemberInfo"
        assert request.headers.get("token") == TOKEN
        info = {
            "id": "2130590589504368641",
            "nickname": "测试学员",
            "mobile": "13800000000",
            "password": "md5secret",
        }
        data = {"userInfo": info} if with_user else {}
        return httpx.Response(200, json={"success": success, "code": code, "data": data})

    return HttpClient(BASE, transport=httpx.MockTransport(handler))


def test_login_success_returns_token():
    token = login("13800000000", "pwd", client=_login_client(True, 20000, TOKEN))
    assert token == TOKEN


@pytest.mark.parametrize(
    "success,code,token",
    [
        (False, 20002, None),  # 上游业务失败（含暂时封号）
        (True, 20000, None),  # 成功但没有 token
        (False, 40001, "leaked-token"),
    ],
)
def test_login_failure_never_returns_token(success, code, token):
    with pytest.raises(UnauthorizedError):
        login("13800000000", "pwd", client=_login_client(success, code, token))


def test_login_upstream_down_fails_closed():
    with pytest.raises(UnauthorizedError):
        login("13800000000", "pwd", client=_login_client(True, 20000, TOKEN, raise_exc=True))


def test_verify_token_returns_only_safe_fields():
    identity = verify_token(TOKEN, client=_info_client())
    assert identity.studentId == "2130590589504368641"
    assert identity.nickname == "测试学员"
    # 敏感字段不在身份对象上
    assert not hasattr(identity, "mobile")
    assert not hasattr(identity, "password")


@pytest.mark.parametrize(
    "client",
    [_info_client(success=False, code=401), _info_client(with_user=False)],
)
def test_verify_token_failure(client):
    with pytest.raises(UnauthorizedError):
        verify_token(TOKEN, client=client)


def test_login_route_returns_student_id_and_hides_sensitive(monkeypatch):
    monkeypatch.setattr(auth_routes, "login", lambda *a, **k: TOKEN)
    monkeypatch.setattr(
        auth_routes,
        "verify_token",
        lambda *a, **k: type("I", (), {"studentId": "u1", "nickname": "学员"})(),
    )
    client = TestClient(create_app())
    resp = client.post(
        "/api/v1/auth/login", json={"mobile": "13800000000", "password": "pwd"}
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["token"] == TOKEN
    assert data["studentId"] == "u1"
    assert "mobile" not in data and "password" not in data


def test_me_route_rejects_missing_credential():
    client = TestClient(create_app())
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == 40100
