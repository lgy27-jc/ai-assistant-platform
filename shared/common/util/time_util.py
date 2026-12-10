"""API 时间格式工具。

约定（全员必须遵守）：
- 数据库统一存 naive UTC（见 `db.base.utcnow`）；
- 对外 JSON 一律返回带时区的 ISO 8601（默认 +08:00），避免前端差 8 小时；
- 只给日期时用 `to_date_str`（如学情趋势的 periodDate）。
"""

from datetime import datetime, timezone

from shared.common.util.date_util import CHINA_TZ


def to_api_time(value: datetime | None, *, tz=CHINA_TZ) -> str | None:
    """naive UTC / 任意 aware datetime -> `2026-12-10T12:00:00+08:00`。"""
    if value is None:
        return None
    aware = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return aware.astimezone(tz).isoformat(timespec="seconds")


def to_date_str(value: datetime | None, *, tz=CHINA_TZ) -> str | None:
    """转成 `YYYY-MM-DD`（按中国时区取日）。"""
    if value is None:
        return None
    aware = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return aware.astimezone(tz).date().isoformat()


def parse_api_time(text: str | None) -> datetime | None:
    """解析带时区 ISO 字符串为 aware datetime；解析失败返回 None。"""
    if not text:
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=CHINA_TZ)


def utc_iso(value: datetime | None) -> str | None:
    """数据库时间 -> 带 Z 的 UTC ISO（与 to_api_time 二选一，项目统一用 to_api_time）。"""
    if value is None:
        return None
    aware = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
