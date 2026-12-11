"""售前 FAQ 构建、稠密检索及演示初始化入口。"""

import pytest
from sqlalchemy import select

from contexts.sales_assistant.infrastructure import build_faq, faq, init_demo
from contexts.sales_assistant.infrastructure.demo_tables import SalesRep
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.session import session_scope
from shared.infrastructure.testing import reset_all


def test_demo_initialization_preserves_existing_sales_reps(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    reset_all()
    try:
        init_demo.main()
        with session_scope() as db:
            db.get(SalesRep, "sales_demo_a").name = "已自定义的销售"

        init_demo.main()
        with session_scope() as db:
            reps = db.scalars(select(SalesRep).order_by(SalesRep.position)).all()
            assert [(rep.rep_id, rep.name) for rep in reps] == [
                ("sales_demo_a", "已自定义的销售"),
                ("sales_demo_b", "演示销售 B"),
            ]
    finally:
        reset_all()


@pytest.mark.parametrize("candidate", ["published_faq", "待发布", "bad-name", "existing_faq"])
def test_faq_builder_rejects_unsafe_or_existing_candidate(monkeypatch, candidate):
    settings = Settings(faq_collection="published_faq")
    monkeypatch.setattr(build_faq, "collection_exists", lambda name, **_: name == "existing_faq")

    def unexpected_build(*args, **kwargs):
        pytest.fail("该集合不应被写入")

    monkeypatch.setattr(build_faq, "build_collection", unexpected_build)
    with pytest.raises(ValueError, match="集合"):
        build_faq.build_candidate(candidate, settings)


@pytest.mark.parametrize("has_trial_result", [True, False])
def test_faq_candidate_must_retrieve_both_enrollment_and_trial(monkeypatch, has_trial_result):
    settings = Settings(faq_collection="published_faq", retrieval_top_k=3, faq_score_threshold=0.7)
    candidate = "candidate_faq"
    queries = []

    def build(name, documents, *, settings, metadatas):
        assert name == candidate
        assert settings.faq_collection == "published_faq"
        assert len(documents) == len(metadatas) == len(faq.load_faq())
        assert all(
            text == f"{entry['question']}\n{entry['answer']}"
            for text, entry in zip(documents, metadatas, strict=True)
        )
        return "candidate_faq_d8"

    def search(name, query, *, settings, top_k, score_threshold):
        assert name == candidate and settings.faq_collection == "published_faq"
        assert (top_k, score_threshold) == (3, 0.7)
        queries.append(query)
        if query == "可以试听吗？" and not has_trial_result:
            return []
        return [{"metadata": {"question": query}}]

    monkeypatch.setattr(build_faq, "collection_exists", lambda *args, **kwargs: False)
    monkeypatch.setattr(build_faq, "build_collection", build)
    monkeypatch.setattr(build_faq, "search_similar", search)
    if has_trial_result:
        assert build_faq.build_candidate(candidate, settings) == "candidate_faq_d8"
    else:
        with pytest.raises(ValueError, match="未通过检索校验（试听）"):
            build_faq.build_candidate(candidate, settings)
    assert queries == ["如何报名入学？", "可以试听吗？"]
    assert settings.faq_collection == "published_faq"


def test_dense_faq_validates_metadata_and_handles_empty_hits(monkeypatch):
    settings = Settings(faq_collection="published_faq", retrieval_top_k=2, faq_score_threshold=0.6)
    entry = faq.load_faq()[0]

    def search(name, query, *, settings, top_k, score_threshold):
        assert name == "published_faq"
        assert (top_k, score_threshold) == (2, 0.6)
        if query == "无匹配":
            return []
        if query == "损坏的资料":
            return [{"metadata": {}}]
        return [{"metadata": entry.model_dump()}]

    monkeypatch.setattr(faq, "search_similar", search)
    dense = faq.DenseFaq(settings)
    assert dense.search(entry.question) == (entry,)
    assert dense.search("无匹配") == ()
    with pytest.raises(ExternalServiceError, match="暂时无法核实售前资料"):
        dense.search("损坏的资料")
