"""SQLAlchemy Base 与 UTC 时间工具。"""

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """所有 ORM 模型的基类。"""


def utcnow() -> datetime:
    """返回不带时区信息的 UTC 当前时间。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def china_today_start_utc() -> datetime:
    """获取中国时区（UTC+8）今天 00:00 对应的 UTC 时间。

    用于每日限额统计的边界。
    """
    tz_utc8 = timezone(timedelta(hours=8))
    now_utc8 = datetime.now(tz_utc8)
    today_start_utc8 = now_utc8.replace(hour=0, minute=0, second=0, microsecond=0)
    return today_start_utc8.astimezone(timezone.utc)
