"""服务启动即预热：由 `api/main.py` 的 lifespan 按开关调用，默认关闭。

背景：冷启动模型要 20~90 秒，原先只在打开试用页或第一次提问时才开始加载，
用户登录后进入答疑页还要等。这里锁三件容易写错的事：
**默认不触发（测试/部署不能白占内存）**、**开关打开时启动就触发一次**、**不阻塞启动**。
"""

import pytest
from fastapi.testclient import TestClient

from api.main import create_app, start_teaching_warmup
from contexts.teaching_assistant.infrastructure import warmup
from shared.infrastructure.config import Settings
from shared.infrastructure.testing import reset_all


@pytest.fixture(autouse=True)
def _clean_state():
    warmup.reset_warm_up_state()
    reset_all()
    yield
    warmup.reset_warm_up_state()
    reset_all()


def _spy(monkeypatch) -> list:
    calls: list = []

    def fake_start(settings=None) -> bool:
        calls.append(settings)
        return True

    monkeypatch.setattr(warmup, "start_warm_up", fake_start)
    return calls


def test_switch_off_by_default_does_not_trigger(monkeypatch):
    monkeypatch.setenv("TEACHING_WARMUP_ON_STARTUP", "false")
    calls = _spy(monkeypatch)

    assert start_teaching_warmup(Settings()) is False
    assert calls == []


def test_switch_on_triggers_once_with_settings(monkeypatch):
    monkeypatch.setenv("TEACHING_WARMUP_ON_STARTUP", "true")
    calls = _spy(monkeypatch)
    settings = Settings()

    assert settings.teaching_warmup_on_startup is True
    assert start_teaching_warmup(settings) is True
    assert len(calls) == 1
    assert calls[0] is settings


def test_lifespan_triggers_warmup_when_enabled(monkeypatch):
    monkeypatch.setenv("TEACHING_WARMUP_ON_STARTUP", "true")
    calls = _spy(monkeypatch)

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200

    assert len(calls) == 1
    assert calls[0].teaching_warmup_on_startup is True


def test_lifespan_does_not_trigger_warmup_by_default(monkeypatch):
    # 显式覆盖本地 .env（可能被用户设成 true），验证默认配置下启动不预热
    monkeypatch.setenv("TEACHING_WARMUP_ON_STARTUP", "false")
    calls = _spy(monkeypatch)

    with TestClient(create_app()) as client:
        assert client.get("/health").status_code == 200

    assert calls == []
    assert warmup.status()["status"] == "idle"


def test_missing_module_skips_without_breaking_startup(monkeypatch):
    """助教模块未交付时路由会自动跳过，启动预热也不能把服务带崩。"""
    import sys

    monkeypatch.setenv("TEACHING_WARMUP_ON_STARTUP", "true")
    monkeypatch.setitem(sys.modules, "contexts.teaching_assistant.infrastructure.warmup", None)

    assert start_teaching_warmup(Settings()) is False
