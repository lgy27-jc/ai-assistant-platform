"""测试使用独立的临时 SQLite，绝不触碰 ai-assistant-platform 的真实数据库。"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

_TEST_DIR = Path(tempfile.mkdtemp(prefix="ai-admin-test-"))
os.environ["ADMIN_DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
# 主项目根目录 = backend/tests 往上四级（仓库根），不再硬编码某台机器的路径
os.environ["ADMIN_PROJECT_ROOT"] = str(Path(__file__).resolve().parents[3])
os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "test123"
os.environ["ADMIN_TOKEN_SECRET"] = "unit-test-secret"
os.environ["ADMIN_CORS_ORIGINS"] = "*"

from app.database import clear_schema_cache, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    clear_schema_cache()
    yield
    clear_schema_cache()


@pytest.fixture
def client():
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(client):
    response = client.post(
        "/admin-api/auth/login",
        json={"username": "admin", "password": "test123"},
    )
    assert response.status_code == 200, response.text
    token = response.json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}
