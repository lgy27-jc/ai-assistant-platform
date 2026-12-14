"""本目录与根 tests 并列，显式复用同一组隔离环境、数据库和路由夹具。"""

import pytest

from contexts.sales_assistant.application.agent import agent_policy
from tests.conftest import app, client, db_engine, db_session, fake_llm, isolated_runtime

__all__ = ["app", "client", "db_engine", "db_session", "fake_llm", "isolated_runtime"]


@pytest.fixture(autouse=True)
def sales_runtime(isolated_runtime, monkeypatch):
    monkeypatch.setenv("COURSE_API_BASE_URL", "")
    monkeypatch.setenv("SALES_SUPPORT_PHONE", "123456789")
    monkeypatch.setenv("SALES_FAQ_MODE", "markdown")
    monkeypatch.setenv("DOMAIN_AUTO_MOUNT", "true")
    agent_policy.cache_clear()
    yield
    agent_policy.cache_clear()
