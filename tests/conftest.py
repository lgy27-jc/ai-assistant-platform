"""全组共用 pytest 基座（组长维护）。

组员写测试时直接用这些 fixture，不要自己连 `./ai_assistant.db`：

    def test_xxx(client, db_session, fake_llm):
        ...

覆盖点：
- 环境变量固定为 SQLite 内存库 + Fake LLM + Fake Embedding；
- `db_dep` / `llm_dep` 被 override，接口测试不会触网、不写本地库；
- 每个用例前后重置 Settings / engine / LLM / 向量客户端缓存。
"""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from shared.infrastructure.dependencies import LazyLLM, db_dep, lazy_llm_dep, llm_dep
from shared.infrastructure.llm import FakeLLMAdapter
from shared.infrastructure.testing import build_test_engine, reset_all

# Milvus Lite 在进程退出时会写 info 日志，测试结束后 stderr 已关闭会刷屏
logging.getLogger("milvus_lite").setLevel(logging.CRITICAL)


@pytest.fixture(autouse=True)
def isolated_runtime(monkeypatch, tmp_path):
    """所有测试默认运行在隔离环境，避免污染开发库与外部服务。"""
    monkeypatch.setenv("ENVIRONMENT", "dev")
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("LLM_PROVIDER", "fake")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "fake")
    monkeypatch.setenv("MILVUS_URI", str(tmp_path / "milvus.db"))
    # 组长注入的课程目录会触网；所有测试统一关闭，需要时用 MockTransport 显式测。
    monkeypatch.setenv("MBZ_PUBLIC_CATALOG_ENABLED", "false")
    # .env 里有真实 MBZ 凭据；必须清空，否则组员 get_course_client 会走真实网络。
    monkeypatch.setenv("MBZ_TOKEN", "")
    monkeypatch.setenv("MBZ_MEMBER_MOBILE", "")
    monkeypatch.setenv("MBZ_MEMBER_PASSWORD", "")
    monkeypatch.setenv("DEBUG", "false")
    reset_all()
    yield
    reset_all()


@pytest.fixture()
def db_engine() -> Engine:
    engine = build_test_engine("sqlite://")
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(db_engine: Engine) -> Session:
    with Session(db_engine) as session:
        yield session


@pytest.fixture()
def seed_purchase():
    """给学员补已购记录（v1.5 出题/考试准入前置），供需要的用例显式调用。

    用法：
        def test_x(db_session, seed_purchase):
            seed_purchase(db_session, "stu_1", "c_1")
            ...

    故意不做成 autouse：未购 403 用例必须能在没有已购记录的环境下验证准入。
    """
    from datetime import datetime, timezone

    from shared.infrastructure.db.models import StudentCourse

    def _seed(session: Session, student_id: str, course_id: str) -> StudentCourse:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        row = StudentCourse(
            id=f"t_purchase_{student_id}_{course_id}"[:64],
            studentId=student_id,
            courseId=course_id,
            purchasedAt=now,
            syncedAt=now,
        )
        session.add(row)
        session.flush()
        return row

    return _seed


@pytest.fixture()
def fake_llm() -> FakeLLMAdapter:
    return FakeLLMAdapter(default_reply="fake reply")


@pytest.fixture()
def app(db_engine: Engine, fake_llm: FakeLLMAdapter):
    from api.main import create_app

    application = create_app()

    def _db_override():
        with Session(db_engine) as session:
            yield session

    application.dependency_overrides[db_dep] = _db_override
    application.dependency_overrides[llm_dep] = lambda: fake_llm
    application.dependency_overrides[lazy_llm_dep] = lambda: LazyLLM(lambda: fake_llm)
    # 默认禁止任何课程目录触网；需要真实数据的测试自行覆盖此依赖。
    from contexts.self_practice.interface.dependencies import get_course_client

    application.dependency_overrides[get_course_client] = lambda: None
    yield application
    application.dependency_overrides.clear()


@pytest.fixture()
def client(app) -> TestClient:
    return TestClient(app, raise_server_exceptions=False)
