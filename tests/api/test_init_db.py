"""数据库初始化责任测试：dev + SQLite 自动建表，prod / MySQL 不自动建表。"""

from api import init_db, main
from shared.infrastructure.config import Settings


def test_prepare_database_creates_dev_sqlite_tables(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "create_all", lambda: calls.append(True))

    assert main.prepare_database(Settings(environment="dev", database_url="sqlite://")) is True
    assert calls == [True]


def test_prepare_database_does_not_touch_prod_or_mysql(monkeypatch):
    calls = []
    monkeypatch.setattr(main, "create_all", lambda: calls.append(True))

    assert main.prepare_database(Settings(environment="prod", database_url="sqlite://")) is False
    assert (
        main.prepare_database(
            Settings(environment="dev", database_url="mysql+pymysql://u:p@h/db")
        )
        is False
    )
    assert calls == []


def test_init_db_command_calls_create_all(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(init_db, "get_settings", lambda: Settings(database_url="sqlite://"))
    monkeypatch.setattr(init_db, "create_all", lambda: calls.append(True))

    init_db.main([])

    assert calls == [True]
    assert "sqlite://" in capsys.readouterr().out


def test_init_db_reset_drops_then_creates(monkeypatch):
    calls = []
    monkeypatch.setattr(init_db, "get_settings", lambda: Settings(database_url="sqlite://"))
    monkeypatch.setattr(init_db, "drop_all", lambda: calls.append("drop"))
    monkeypatch.setattr(init_db, "create_all", lambda: calls.append("create"))

    init_db.main(["--reset"])

    assert calls == ["drop", "create"]
