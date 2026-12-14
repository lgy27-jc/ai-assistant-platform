"""学情接口身份语义：匿名 401/40100、错人 403/40300、本人 200（docs/api-contract.md §3）。

本模块**刻意不使用** ``tests.learning_analytics.support`` 的自报身份替身：这里要验证
的就是真实 ``get_identity`` / ``resolve_student_id`` 的行为，替身会让 403 永远不触发。
上游 token 校验只用测试替身拦住（离线、不触网），不改变被测的身份解析代码。
"""

from datetime import datetime

import pytest

from contexts.learning_analytics.interface import routes as analytics_routes
from shared.common.exception import UnauthorizedError
from shared.infrastructure.auth import dependencies as auth_dependencies
from shared.infrastructure.auth.dependencies import get_identity, resolve_student_id
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from shared.infrastructure.db.models import PracticeSession

PATH = "/api/v1/analytics/student"


def test_route_uses_shared_identity_objects():
    """路由必须直接引用 shared 的同一函数对象，包装会让 dependency_overrides 静默失效。"""
    assert analytics_routes.get_identity is get_identity
    assert analytics_routes.resolve_student_id is resolve_student_id


def test_anonymous_is_401_without_login(client):
    response = client.get(f"{PATH}/stu_1")

    assert response.status_code == 401
    body = response.json()
    assert body["code"] == 40100
    assert "登录" in body["message"]


def test_rejected_token_is_401(client, monkeypatch):
    """带 token 但上游判定失效：统一 401/40100，不泄露上游细节。"""

    def reject(_token, *, settings=None, client=None):
        raise UnauthorizedError("登录已失效，请重新登录")

    monkeypatch.setattr(auth_dependencies, "verify_token", reject)

    response = client.get(f"{PATH}/stu_1", headers={"Authorization": "Bearer stale"})

    assert response.status_code == 401
    assert response.json()["code"] == 40100


def test_other_student_is_403(client):
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="stu_1")

    response = client.get(f"{PATH}/stu_2")

    assert response.status_code == 403
    assert response.json()["code"] == 40300


def test_matching_student_is_200_and_scoped_to_token(client, db_session):
    """本人 200，且统计范围只认 token 身份：同路径别人的数据不得混入。"""
    db_session.add(
        PracticeSession(
            practiceId="other",
            studentId="stu_2",
            status="submitted",
            submittedAt=datetime(2026, 12, 9, 9),
        )
    )
    db_session.commit()
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="stu_1")

    response = client.get(f"{PATH}/stu_1")

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["profile"]["lastActiveAt"] is None
    assert data["profile"]["overallAccuracy"] is None
    assert data["masteryTrend"] == data["weakPoints"] == []


@pytest.mark.parametrize("header", ["token", "Authorization"])
def test_both_credential_headers_are_accepted(client, monkeypatch, header):
    """`token` 与 `Authorization: Bearer` 两种请求头都要认（前端与调试工具各用一种）。"""
    seen: list[str] = []

    def accept(token, *, settings=None, client=None):
        seen.append(token)
        return MbzIdentity(studentId="stu_1")

    monkeypatch.setattr(auth_dependencies, "verify_token", accept)
    value = "tok_abc" if header == "token" else "Bearer tok_abc"

    response = client.get(f"{PATH}/stu_1", headers={header: value})

    assert response.status_code == 200
    assert seen == ["tok_abc"]
