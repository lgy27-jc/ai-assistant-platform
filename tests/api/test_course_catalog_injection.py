"""公共课程目录注入策略：不触网，只验证依赖装配决策。"""

from api.main import create_app, has_mbz_purchased_credentials, install_course_catalog
from contexts.self_practice.interface.dependencies import get_course_client
from fastapi import FastAPI
from shared.infrastructure.config import Settings


def test_disabled_by_setting(monkeypatch):
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "false")
    app = FastAPI()
    assert install_course_catalog(app, Settings()) is False
    assert get_course_client not in app.dependency_overrides


def test_credentials_keep_team_client(monkeypatch):
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "true")
    monkeypatch.setenv("MBZ_TOKEN", "test-token")
    assert has_mbz_purchased_credentials() is True
    app = FastAPI()
    assert install_course_catalog(app, Settings()) is False
    assert get_course_client not in app.dependency_overrides


def test_injects_public_catalog_without_credentials(monkeypatch):
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "true")
    monkeypatch.delenv("MBZ_TOKEN", raising=False)
    monkeypatch.delenv("MBZ_MEMBER_MOBILE", raising=False)
    monkeypatch.delenv("MBZ_MEMBER_PASSWORD", raising=False)
    assert has_mbz_purchased_credentials() is False
    app = FastAPI()
    assert install_course_catalog(app, Settings()) is True
    assert get_course_client in app.dependency_overrides
    # 惰性：装配时不触网，首次调用端口才拉数据
    assert app.dependency_overrides[get_course_client]() is not None


def test_create_app_works_with_public_catalog_setting(monkeypatch):
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "true")
    app = create_app()
    assert get_course_client in app.dependency_overrides
