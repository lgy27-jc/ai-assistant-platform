"""模拟四名组员调用组长提供的 shared / api 能力。

这些用例**不写业务领域实现**，只验证公共层在组员实际用法下可用，
并且不会因为某位组员交付了 routes.py / adapter 就变红（交付前后都成立）。
"""

from __future__ import annotations

import sys
import types
from datetime import timedelta

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

import composition.dependencies as comp_deps
from api.routes import DOMAIN_ROUTERS, include_domain_routers
from composition.producers import build_grading_adapter, build_question_adapter
from shared.common.util.concurrency import parallel_map
from shared.infrastructure.config import Settings
from shared.infrastructure.db.base import china_today_start_utc, utcnow
from shared.infrastructure.db.models.business import (
    ConversationMessage,
    Lead,
    PracticeAnswer,
    PracticeQuestion,
    PracticeSession,
)
from shared.infrastructure.dependencies import llm_dep
from shared.infrastructure.embeddings import FakeEmbeddings
from shared.infrastructure.llm import FakeLLMAdapter
from shared.infrastructure.memory import InMemoryStore


def test_jiajun_sales_calls(db_session):
    """家俊：会话记忆 + LLM 话术 + 线索/会话落库（含溯源字段）。"""
    llm = FakeLLMAdapter(["为你推荐 Java 基础课程"])
    memory = InMemoryStore()
    memory.set("sales:conv_1", "direction=后端开发", ttl=300)
    assert memory.get("sales:conv_1") == "direction=后端开发"

    reply = llm.chat("推荐课程", system="你是课程顾问")
    assert reply.content == "为你推荐 Java 基础课程"
    assert reply.usage["totalTokens"] > 0

    db_session.add(
        Lead(leadId="lead_1", phone="13800000000", direction="后端开发", source="sales")
    )
    db_session.add(
        ConversationMessage(
            messageId="m1",
            conversationId="conv_1",
            role="assistant",
            message=reply.content,
            source="sales",
            meta={"intent": "course_intro"},
        )
    )
    db_session.commit()

    stored = db_session.get(Lead, "lead_1")
    assert stored.phone == "13800000000"
    assert db_session.scalar(select(func.count()).select_from(ConversationMessage)) == 1


def test_chengcheng_teaching_calls(tmp_path):
    """承丞：课件切块向量化 + 带 metadata 溯源检索；sources 可落库。"""
    from shared.infrastructure.vectorstore import build_collection, search_similar

    settings = Settings(
        milvus_uri=str(tmp_path / "teaching.db"),
        embedding_provider="fake",
        retrieval_score_threshold=0.0,
    )
    build_collection(
        "teaching_assistant_chunks_test",
        ["面向对象：多态指同一接口不同实现"],
        settings=settings,
        metadatas=[{"chapterId": "ch_1", "title": "面向对象", "headingPath": "第3章 > 多态"}],
    )
    hits = search_similar(
        "teaching_assistant_chunks_test", "什么是多态", settings=settings, top_k=3
    )

    assert hits
    assert hits[0]["metadata"]["headingPath"] == "第3章 > 多态"
    assert isinstance(FakeEmbeddings().embed_query("测试"), list)


def test_zhihao_practice_calls(db_session):
    """志豪：练习会话/题目/作答落库 + 每日限额边界 + 题型/分值字段。"""
    today = china_today_start_utc()
    db_session.add(
        PracticeSession(
            practiceId="pr_1",
            studentId="stu_1",
            courseId="course_1",
            courseTitle="Python 基础",
            chapterId="ch_1",
            sessionType="practice",
            startedAt=today + timedelta(minutes=1),
        )
    )
    db_session.add(
        PracticeSession(
            practiceId="pr_0",
            studentId="stu_1",
            sessionType="practice",
            startedAt=today - timedelta(minutes=5),
        )
    )
    db_session.add(
        PracticeQuestion(
            questionId="pr_1-01",
            practiceId="pr_1",
            questionType="indefinite",
            content={"stem": "以下哪项正确？", "options": []},
            referenceAnswer=[0],
        )
    )
    db_session.add(
        PracticeAnswer(
            answerId="a1",
            practiceId="pr_1",
            questionId="pr_1-01",
            studentId="stu_1",
            answerContent={"selected": [0]},
            isCorrect=True,
            score=1.0,
            maxScore=1.0,
        )
    )
    db_session.commit()

    count = db_session.scalar(
        select(func.count())
        .select_from(PracticeSession)
        .where(
            PracticeSession.studentId == "stu_1",
            PracticeSession.startedAt >= china_today_start_utc(),
        )
    )
    assert count == 1

    # 同一练习同一题重复作答必须被唯一约束拦住（防重复提交污染学情）
    db_session.add(
        PracticeAnswer(
            answerId="a2",
            practiceId="pr_1",
            questionId="pr_1-01",
            studentId="stu_1",
            answerContent={"selected": [1]},
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_shiqi_grading_and_analytics_calls(db_session):
    """仕麒：批改结果落库 + 转人工状态 + LLM 解释 + 只读聚合。"""
    llm = FakeLLMAdapter(["本题概念正确，但表述可更严谨。"])
    feedback = llm.chat("请批改这道题", system="按 rubric 评分").content

    db_session.add(
        PracticeAnswer(
            answerId="a2",
            practiceId="pr_1",
            questionId="pr_1-02",
            studentId="stu_1",
            answerContent={"text": "我的作答"},
            isCorrect=False,
            score=0.5,
            maxScore=1.0,
            feedback=feedback,
            gradingStatus="auto",
        )
    )
    db_session.commit()

    accuracy = db_session.scalar(
        select(func.avg(PracticeAnswer.score)).where(PracticeAnswer.studentId == "stu_1")
    )
    assert float(accuracy) == 0.5


def test_producer_composition_is_delivery_proof(fake_llm):
    """生产者未交付 -> 明确错误；已交付 -> 具备端口要求的方法。两者都不应挂测试。"""
    for factory in (build_question_adapter, build_grading_adapter):
        try:
            adapter = factory(llm=fake_llm, settings=Settings(llm_provider="fake"))
        except RuntimeError as exc:
            assert "尚未交付" in str(exc)
        else:
            assert adapter is not None
            assert hasattr(adapter, "generate_by_video") or hasattr(adapter, "grade")


def test_producer_dependency_uses_injected_llm(monkeypatch, fake_llm):
    """组合根必须接收 FastAPI 注入的 LLM，保证测试只 override llm_dep 即可。"""
    captured: dict = {}

    def stub_build(*, llm=None, settings=None):
        captured["llm"] = llm
        return "adapter"

    monkeypatch.setattr(comp_deps, "build_question_adapter", stub_build)

    app = FastAPI()

    @app.get("/probe")
    def probe(adapter=Depends(comp_deps.question_adapter_dep)):
        return {"adapter": adapter, "sameLlm": captured["llm"] is fake_llm}

    app.dependency_overrides[llm_dep] = lambda: fake_llm
    body = TestClient(app).get("/probe").json()
    assert body["adapter"] == "adapter"
    assert body["sameLlm"] is True


def test_domain_router_auto_mount_and_prefix_guard(monkeypatch):
    """路由自动发现：加统一前缀；领域自带 /api 前缀要立刻报错。"""
    module = types.ModuleType("contexts.sales_assistant.interface.routes")
    router = APIRouter()

    @router.get("/ping")
    def ping():
        return {"pong": True}

    module.router = router
    monkeypatch.setitem(sys.modules, module.__name__, module)

    app = FastAPI()
    mounted = include_domain_routers(app)
    assert module.__name__ in mounted
    # FastAPI 0.162 用 _IncludedRouter 包装子路由，不再展平到 app.routes；
    # 以真实 HTTP 调用验证前缀生效，避免依赖内部结构。
    assert TestClient(app).get("/api/v1/sales/ping").status_code == 200

    bad_module = types.ModuleType("contexts.sales_assistant.interface.routes")
    bad_router = APIRouter(prefix="/api/v1/sales")

    @bad_router.get("/ping")
    def bad_ping():
        return {"pong": True}

    bad_module.router = bad_router
    monkeypatch.setitem(sys.modules, bad_module.__name__, bad_module)
    with pytest.raises(RuntimeError, match="不要自带"):
        include_domain_routers(FastAPI())


def test_router_prefix_registry_matches_docs():
    assert {spec.prefix for spec in DOMAIN_ROUTERS} == {
        "/api/v1/sales",
        "/api/v1/teaching",
        "/api/v1/analytics",
        "/api/v1/practice",
        "/api/v1/admin",
    }


def test_parallel_map_available_for_multi_video_generation():
    """多视频并行出题的基础能力：保序 + 单条失败不影响整体 + 传 traceId。"""
    result = parallel_map([1, 2, 3], lambda value: value * 2 if value != 2 else 1 / 0)
    assert result.results == [2, 6]
    assert [item for item, _ in result.errors] == [2]


def test_utcnow_boundary_is_naive_utc():
    assert utcnow().tzinfo is None
