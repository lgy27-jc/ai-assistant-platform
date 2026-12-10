"""数据库会话（SQLite/MySQL 可切换，待实现）。"""

from collections.abc import Iterator

from sqlalchemy.orm import Session


def get_session() -> Iterator[Session]:
    raise NotImplementedError
