"""验收用例夹具：复用团队基座，只注入脚本化模型应答。

`app` / `client` / `db_session` / `fake_llm` 全部来自 `tests/conftest.py`；
本包只把 `fake_llm` 的应答脚本化，保证同一输入得到同一结果。
"""

from __future__ import annotations

import pytest

from contexts.self_practice.interface.dependencies import get_identity
from shared.infrastructure.auth.mbz_identity import MbzIdentity
from shared.infrastructure.llm import FakeLLMAdapter
from tests.acceptance.harness import make_responder


@pytest.fixture(autouse=True)
def scripted_model(fake_llm: FakeLLMAdapter) -> FakeLLMAdapter:
    fake_llm.responder = make_responder(
        scores={"满分样本": 100.0, "零分样本": 0.0},
        fail_markers={"待评样本"},
    )
    return fake_llm


@pytest.fixture(autouse=True)
def login_as(client):
    """验收用例默认以 student-a 登录（练习/考试接口已接入 token 鉴权）。

    用例内需要换身份时调用 ``login_as(OTHER)``；需要验证匿名请求时，
    移除覆盖：``client.app.dependency_overrides.pop(get_identity, None)``。
    """
    default = "student-a"

    def _login(student_id: str = default) -> str:
        client.app.dependency_overrides[get_identity] = (
            lambda: MbzIdentity(studentId=student_id)
        )
        return student_id

    _login()
    return _login
