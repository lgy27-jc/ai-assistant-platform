"""课程目录注入策略（不触网，只验证装配决策）。"""

from fastapi import FastAPI

from api.main import create_app, has_mbz_purchased_credentials, install_course_catalog
from contexts.self_practice.interface.dependencies import get_course_client
from shared.infrastructure.config import Settings


def _settings(**overrides) -> Settings:
    """显式构造，不读 .env 里的真实凭据，避免测试触网/误登录。"""
    values = {
        "mbz_public_catalog_enabled": True,
        "mbz_token": "",
        "mbz_member_mobile": "",
        "mbz_member_password": "",
    }
    values.update(overrides)
    return Settings(**values)


def test_disabled_by_setting():
    app = FastAPI()
    assert install_course_catalog(app, _settings(mbz_public_catalog_enabled=False)) is False
    assert get_course_client not in app.dependency_overrides


def test_credentials_inject_purchased_catalog():
    settings = _settings(mbz_token="test-token")
    assert has_mbz_purchased_credentials(settings) is True
    app = FastAPI()
    assert install_course_catalog(app, settings) is True
    catalog = app.dependency_overrides[get_course_client]()
    assert type(catalog).__name__ == "PurchasedMbzCourseCatalog"


def test_public_catalog_without_credentials():
    settings = _settings()
    assert has_mbz_purchased_credentials(settings) is False
    app = FastAPI()
    assert install_course_catalog(app, settings) is True
    catalog = app.dependency_overrides[get_course_client]()
    assert type(catalog).__name__ == "PublicMbzCourseCatalog"


def test_create_app_works_with_setting_off(monkeypatch):
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "false")
    app = create_app()
    assert get_course_client not in app.dependency_overrides
