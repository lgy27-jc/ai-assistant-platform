"""助教四端点的 token 鉴权回归：匿名 401 / 错人 403 / 本人 200。

与 `test_routes.py` 的分工：那边用替身把身份固定成用例自报值，只验契约形状与
跨学员隔离；这里**不装替身**，匿名分支走真实的 `get_identity`（请求头里没凭证时
在解析阶段就抛 401，不会打到码帮主），有 token 的分支用 override 注入身份、
保留真实的 `resolve_student_id`——于是 403 是生产逻辑给出的判断，不是替身放行。

契约：`docs/api-contract.md` §2 身份约定。
"""

from __future__ import annotations

import pytest

from contexts.self_practice.interface import dependencies as practice_dependencies
from contexts.teaching_assistant.interface import routes as teaching_routes
from contexts.teaching_assistant.interface.dependencies import retriever_dep
from shared.infrastructure.auth import dependencies as shared_auth
from shared.infrastructure.auth.dependencies import get_identity
from shared.infrastructure.auth.mbz_identity import MbzIdentity

ASK = "/api/v1/teaching/ask"
LIST = "/api/v1/teaching/conversations"
DETAIL = "/api/v1/teaching/conversations/conv_any"
DELETE = "/api/v1/teaching/conversations/conv_any"

OWNER = "stu_1"
OTHER = "stu_2"


class _NoHitRetriever:
    """空检索：接口用例不碰 Milvus，也不触发模型调用。"""

    def search(self, query: str, *, top_k: int, score_threshold: float):
        return []


@pytest.fixture()
def empty_retriever(client):
    client.app.dependency_overrides[retriever_dep] = lambda: _NoHitRetriever()


def _login_as(client, student_id: str) -> None:
    """注入可信身份：等价于「token 校验通过，上游返回这个 studentId」。"""
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId=student_id)


def _requests(client, student_id: str | None):
    """四个端点各打一次，返回 (端点, 响应) 列表；`student_id=None` 表示不自报。"""
    body = {"question": "什么是多态？"}
    if student_id is not None:
        body["studentId"] = student_id
    query = {} if student_id is None else {"studentId": student_id}
    return [
        ("ask", client.post(ASK, json=body)),
        ("list", client.get(LIST, params=query)),
        ("detail", client.get(DETAIL, params=query)),
        ("delete", client.delete(DELETE, params=query)),
    ]


def test_anonymous_is_rejected_on_all_four_endpoints(client, empty_retriever):
    for name, response in _requests(client, None):
        assert response.status_code == 401, name
        assert response.json()["code"] == 40100, name


def test_own_identity_passes_on_all_four_endpoints(client, empty_retriever):
    _login_as(client, OWNER)

    for name, response in _requests(client, OWNER):
        # 业务结果：ask 200、list 200、detail/delete 会话不存在 404——
        # 关键是**没有**被 401/403 拦下，说明放行到了业务层。
        assert response.status_code in (200, 404), name
        assert response.json()["code"] in (0, 40400), name


def test_token_identity_alone_is_enough(client, empty_retriever):
    """不自报 studentId 也能用：身份只来自 token。"""
    _login_as(client, OWNER)

    listed = client.get(LIST)

    assert listed.status_code == 200
    assert listed.json()["data"]["total"] == 0


@pytest.mark.parametrize("endpoint", ["ask", "list", "detail", "delete"])
def test_claimed_other_student_is_forbidden(client, empty_retriever, endpoint):
    """带本人有效 token、却把 studentId 改成别人：403/40300，不能读到任何数据。"""
    _login_as(client, OWNER)

    responses = dict(_requests(client, OTHER))
    response = responses[endpoint]

    assert response.status_code == 403, endpoint
    assert response.json()["code"] == 40300, endpoint


def test_forbidden_body_does_not_leak_business_data(client, empty_retriever):
    """403 的响应体里不能夹带会话列表/消息（防止半放行后又在错误里回数据）。"""
    _login_as(client, OWNER)

    body = client.get(LIST, params={"studentId": OTHER}).json()

    assert body["code"] == 40300
    assert body["data"] is None
    assert "items" not in str(body)


def test_routes_share_the_same_identity_objects():
    """防 wrapper：依赖被包一层会让 `dependency_overrides[get_identity]` 静默失效。

    与 `tests/shared/test_auth_dependencies.py` 同一意图，这里补助教侧的断言。
    """
    assert teaching_routes.get_identity is shared_auth.get_identity
    assert teaching_routes.resolve_student_id is shared_auth.resolve_student_id
    assert practice_dependencies.get_identity is shared_auth.get_identity
