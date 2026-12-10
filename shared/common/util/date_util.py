"""零依赖日期时间工具。

中国时区（UTC+8）自然日边界用于「每日出题限额」，避免不同时区部署导致
配额错乱。所有 DB 时间统一用不带时区信息的 UTC 存储（与 ``db/base.utcnow`` 一致）。
"""

from datetime import datetime, timedelta, timezone

CHINA_TZ = timezone(timedelta(hours=8))


def utcnow() -> datetime:
    """返回不带时区信息的 UTC 当前时间（与 DB 列类型一致）。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def china_now() -> datetime:
    """返回当前中国时区（UTC+8）时间，带时区信息。"""
    return datetime.now(CHINA_TZ)


def china_today_start_utc() -> datetime:
    """中国时区「今天 00:00」对应的 UTC 时间（不带时区信息）。

    每日限额按该边界统计，例如 UTC+8 的 2026-12-10 00:00 == UTC 2026-12-09 16:00。
    """
    today_start = china_now().replace(hour=0, minute=0, second=0, microsecond=0)
    return today_start.astimezone(timezone.utc).replace(tzinfo=None)
