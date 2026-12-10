"""会话工厂与事务边界。"""

import pytest
from sqlalchemy.orm import Session, sessionmaker

import shared.infrastructure.db.session as db_session_module
from shared.infrastructure.db.models.business import Lead


def test_session_scope_commits_and_rolls_back(monkeypatch, db_engine):
    factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    monkeypatch.setattr(db_session_module, "get_session_factory", lambda: factory)

    with db_session_module.session_scope() as session:
        session.add(Lead(leadId="l1", source="sales"))

    with Session(db_engine) as session:
        assert session.get(Lead, "l1") is not None

    with pytest.raises(RuntimeError):
        with db_session_module.session_scope() as session:
            session.add(Lead(leadId="l2", source="sales"))
            raise RuntimeError("boom")

    with Session(db_engine) as session:
        assert session.get(Lead, "l2") is None


def test_get_session_rolls_back_on_exception(monkeypatch, db_engine):
    factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    monkeypatch.setattr(db_session_module, "get_session_factory", lambda: factory)

    generator = db_session_module.get_session()
    session = next(generator)
    session.add(Lead(leadId="l3", source="sales"))
    with pytest.raises(RuntimeError):
        generator.throw(RuntimeError("boom"))

    with Session(db_engine) as check:
        assert check.get(Lead, "l3") is None
