"""SQLAlchemy Base 与 UTC 时间工具。"""

from datetime import datetime, timezone

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


def utcnow() -> datetime:
    """返回不带时区信息的 UTC 当前时间。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def china_today_start_utc() -> datetime:
    """返回中国时区当天 00:00 对应的 UTC 时间（待实现）。"""
    raise NotImplementedError
