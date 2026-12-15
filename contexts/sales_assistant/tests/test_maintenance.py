"""售前 FAQ 构建、稠密检索及销售名单初始化。"""

import pytest
from sqlalchemy import select

from contexts.sales_assistant.infrastructure import build_faq, faq, init_demo
from contexts.sales_assistant.infrastructure.demo_tables import SalesRep
from shared.common.exception import ExternalServiceError
from shared.infrastructure.config import Settings
from shared.infrastructure.db.session import session_scope
from shared.infrastructure.testing import reset_all


def test_initialization_only_creates_tables_and_preserves_existing_sales_reps(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    reset_all()
    try:
        init_demo.main()
        with session_scope() as db:
            assert db.scalars(select(SalesRep)).all() == []
            db.add(SalesRep(rep_id="one", name="已自定义的销售", position=1))

        init_demo.main()
        with session_scope() as db:
            reps = db.scalars(select(SalesRep).order_by(SalesRep.position)).all()
            assert [(rep.rep_id, rep.name) for rep in reps] == [
                ("one", "已自定义的销售"),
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
def test_faq_candidate_must_retrieve_published_answers(monkeypatch, has_trial_result):
    settings = Settings(faq_collection="published_faq", retrieval_top_k=3, faq_score_threshold=0.7)
    candidate = "candidate_faq"
    queries = []

    def build(name, documents, *, settings, metadatas):
        assert name == candidate
        assert settings.faq_collection == "published_faq"
        assert len(documents) == len(metadatas) == len(faq.load_faq())
        assert documents == [entry.question for entry in faq.load_faq()]
        assert metadatas == [entry.model_dump() for entry in faq.load_faq()]
        return "candidate_faq_d8"

    def search(name, query, *, settings, top_k, score_threshold):
        assert name == settings.faq_collection == candidate
        assert (top_k, score_threshold) == (3, 0.7)
        queries.append(query)
        if query == "可以试听吗？" and not has_trial_result:
            return []
        return [{"metadata": entry.model_dump()} for entry in faq.MarkdownFaq().search(query)]

    monkeypatch.setattr(build_faq, "collection_exists", lambda *args, **kwargs: False)
    monkeypatch.setattr(build_faq, "build_collection", build)
    monkeypatch.setattr(faq, "search_similar", search)
    monkeypatch.setattr(faq, "collection_exists", lambda *a, **kw: True)
    if has_trial_result:
        assert build_faq.build_candidate(candidate, settings) == "candidate_faq_d8"
        assert {"包就业吗？", "是否可自学？", "零基础应该学什么？"}.issubset(queries)
    else:
        with pytest.raises(ValueError, match="未通过检索校验（试听）"):
            build_faq.build_candidate(candidate, settings)
    assert queries[:2] == ["如何报名入学？", "可以试听吗？"]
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
    monkeypatch.setattr(faq, "collection_exists", lambda *a, **kw: True)
    dense = faq.DenseFaq(settings)
    assert dense.search(entry.question) == (entry,)
    assert dense.search("无匹配") == ()
    with pytest.raises(ExternalServiceError, match="暂时无法核实售前资料"):
        dense.search("损坏的资料")


def test_dense_faq_filters_weak_hits_and_unverified_policies(monkeypatch):
    dense = faq.DenseFaq(Settings())
    hits = [{"metadata": item.model_dump()} for item in faq.load_faq() if "报名" in item.question]
    monkeypatch.setattr(faq, "search_similar", lambda *a, **kw: hits)
    assert dense.search("报名后可以退款吗？") == ()
    assert dense.search("是否可以自学？") == ()
    assert "报名" in dense.search("怎么报名？")[0].question


@pytest.mark.parametrize("source", ["dense", "markdown"])
@pytest.mark.parametrize("recovered", [True, False])
def test_faq_retries_once_and_counts_only_the_final_result(monkeypatch, source, recovered):
    calls = []
    outcomes = []
    entries = faq.load_faq()

    def lookup(*args, **kwargs):
        calls.append(source)
        if len(calls) == 1 or not recovered:
            raise TimeoutError()
        if source == "markdown":
            return entries
        return [{"metadata": entries[0].model_dump()}]

    monkeypatch.setattr(faq.outcomes, "record", lambda name, success: outcomes.append(success))
    monkeypatch.setattr(faq, "search_similar" if source == "dense" else "load_faq", lookup)
    searcher = faq.DenseFaq(Settings()) if source == "dense" else faq.MarkdownFaq()
    if recovered:
        assert searcher.search("我想学编程")[0] == entries[0]
    else:
        with pytest.raises(ExternalServiceError):
            searcher.search("我想学编程")
    assert len(calls) == 2
    assert outcomes == [recovered]


def test_missing_dense_index_is_an_outage_and_never_uses_unpublished_markdown(monkeypatch):
    monkeypatch.setattr(faq, "search_similar", lambda *a, **kw: [])
    monkeypatch.setattr(faq, "collection_exists", lambda *a, **kw: False)
    with pytest.raises(ExternalServiceError):
        faq.DenseFaq(Settings()).search("可以试听吗？")
