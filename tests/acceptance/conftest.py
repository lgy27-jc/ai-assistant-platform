"""验收用例夹具：复用团队基座，只注入脚本化模型应答。

`app` / `client` / `db_session` / `fake_llm` 全部来自 `tests/conftest.py`；
本包只把 `fake_llm` 的应答脚本化，保证同一输入得到同一结果。
"""

from __future__ import annotations

import pytest

from shared.infrastructure.llm import FakeLLMAdapter
from tests.acceptance.harness import make_responder


@pytest.fixture(autouse=True)
def scripted_model(fake_llm: FakeLLMAdapter) -> FakeLLMAdapter:
    fake_llm.responder = make_responder(
        scores={"满分样本": 100.0, "零分样本": 0.0},
        fail_markers={"待评样本"},
    )
    return fake_llm
