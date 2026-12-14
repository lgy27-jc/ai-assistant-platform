"""学情测试共用替身：让用例以自报的 studentId 进入业务流。

练习与学情接口都已接入 token 鉴权；学情各测试模块只验证购买、判分、回顾与
统计，因此统一 override ``get_identity`` 并替换两个路由模块里的身份解析，
不修改生产代码、不调用真实登录或 MBZ。

用法：各模块保留自己的 autouse 夹具调用本函数（同一模块只留一个身份夹具，不叠加）。

职责边界：匿名 401、错人 403、本人 200 由
``tests/learning_analytics/interface/test_student_analytics_auth.py`` 用真实依赖覆盖，
本替身刻意让渡这部分，只保留业务断言。
"""

from __future__ import annotations

from contexts.learning_analytics.interface import routes as analytics_routes
from contexts.self_practice.interface import routes as practice_routes
from shared.infrastructure.auth.dependencies import get_identity
from shared.infrastructure.auth.mbz_identity import MbzIdentity


def install_claimed_student_identity(client, monkeypatch):
    """以用例自报的 studentId 作为身份，跳过 token 与一致性校验。"""
    client.app.dependency_overrides[get_identity] = lambda: MbzIdentity(studentId="test")
    trust_claimed = lambda _identity, claimed: (claimed or "").strip()  # noqa: E731
    for module in (practice_routes, analytics_routes):
        monkeypatch.setattr(module, "resolve_student_id", trust_claimed)
