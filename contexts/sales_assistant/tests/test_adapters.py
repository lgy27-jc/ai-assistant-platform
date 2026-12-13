"""售前课程和 FAQ 适配器的脚手架验证。"""

import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.rules import redact_contacts
from contexts.sales_assistant.infrastructure.catalog import CourseCatalog
from contexts.sales_assistant.infrastructure.faq import MarkdownFaq, load_faq
from shared.infrastructure.config import Settings
from shared.infrastructure.db.models import Course
from shared.infrastructure.http import HttpClient
from shared.infrastructure.testing import build_test_engine


@pytest.mark.parametrize("timeout", [True, False])
def test_course_empty_or_retry_and_fallback(monkeypatch, timeout, synthetic_course_tree):
    monkeypatch.setattr("shared.infrastructure.http.client.time.sleep", lambda _: None)
    engine = build_test_engine("sqlite://")
    settings = Settings(course_api_base_url="http://courses.test", course_api_timeout=0.01)
    calls = []

    def respond(request):
        calls.append((request.url.path, dict(request.url.params)))
        if timeout:
            raise httpx.ReadTimeout("test timeout", request=request)
        return httpx.Response(200, json={"code": 0, "data": {"courses": []}})

    with Session(engine) as db:
        db.add(Course(courseId="c_python", title="Python 基础"))
        db.commit()
        catalog = CourseCatalog(
            db,
            settings,
            client=lambda: HttpClient(
                settings.course_api_base_url, transport=httpx.MockTransport(respond), retries=1
            ),
        )
        direction, job = synthetic_course_tree.job("be_python")
        job = job.model_copy(update={"courseIds": ("remote-course-id",)})
        result = catalog.courses(direction, job)
        assert calls == [
            ("/getFrontCourseList", {"directionId": "backend", "jobId": "be_python"})
        ] * (2 if timeout else 1)
        assert result.degraded == timeout
        assert [course.courseId for course in result.items] == (["c_python"] if timeout else [])
    engine.dispose()


@pytest.mark.parametrize(
    "case",
    json.loads(Path(__file__).with_name("contact-redaction.json").read_text(encoding="utf-8")),
)
def test_redacts_contacts_with_frontend_examples(case):
    assert redact_contacts(case["input"]) == case["expected"]


def test_markdown_faq_preserves_multiline_and_unknown_question():
    entries = load_faq()
    assert len(entries) == 10 and len({item.version for item in entries}) == 1
    assert "\n课程顾问" in entries[0].answer
    faq = MarkdownFaq()
    assert "3 天" in faq.search("我可以试听吗？")[0].answer
    assert faq.search("发票报销政策") == ()


def test_reserved_bm25_rrf_and_rerank():
    # 保留方案，未接入接口。
    from contexts.sales_assistant.infrastructure.hybrid import bm25, reciprocal_rank_fusion, rerank

    entries = load_faq()
    sparse = bm25("报名入学流程", entries)
    assert "报名" in entries[sparse[0]].question
    fusion = reciprocal_rank_fusion(sparse, [sparse[1], sparse[0]])
    assert set(fusion[:2]) == set(sparse[:2])
    selected = [entries[index] for index in fusion[:2]]
    ranked = rerank(
        "如何报名", selected, lambda query, docs: [float("报名流程是什么" in doc) for doc in docs]
    )
    assert "报名" in ranked[0].question
