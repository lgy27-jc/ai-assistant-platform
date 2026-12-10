"""时间与 ID 工具：前端不会再差 8 小时。"""

from datetime import datetime, timedelta

from shared.common.util.id_util import new_id, new_uuid
from shared.common.util.string_util import ensure_prefix, mask_phone
from shared.common.util.time_util import parse_api_time, to_api_time, to_date_str


def test_naive_utc_to_api_time_is_china_offset():
    value = datetime(2026, 12, 10, 4, 0, 0)
    assert to_api_time(value) == "2026-12-10T12:00:00+08:00"
    assert to_date_str(value) == "2026-12-10"
    assert to_api_time(None) is None


def test_parse_api_time_roundtrip():
    parsed = parse_api_time("2026-12-10T12:00:00+08:00")
    assert parsed is not None
    assert parsed.utcoffset() == timedelta(hours=8)
    assert parse_api_time("not-a-time") is None


def test_new_id_prefix_and_uniqueness():
    value = new_id("pr")
    assert value.startswith("pr_")
    assert len(value) == len("pr_") + 12
    assert len({new_id("pr") for _ in range(100)}) == 100
    assert len(new_uuid()) == 32


def test_mask_phone_and_prefix():
    assert mask_phone("13800000000") == "138****0000"
    assert mask_phone("123") == "123"
    assert ensure_prefix("conv_1", "sales:") == "sales:conv_1"
    assert ensure_prefix("sales:conv_1", "sales:") == "sales:conv_1"
