"""通用工具单测。"""

from datetime import datetime, timedelta, timezone

from shared.common.util.date_util import china_today_start_utc, utcnow
from shared.common.util.json_util import dumps, extract_json, loads
from shared.common.util.string_util import is_blank, normalize_whitespace, truncate


def test_string_utils():
    assert is_blank(None) and is_blank("  \n")
    assert not is_blank("x")
    assert normalize_whitespace(" a\t b\n c ") == "a b c"
    assert truncate("abcdef", 4) == "a..."
    assert truncate("abc", 4) == "abc"
    assert truncate("abcdef", 2) == ".."


def test_json_roundtrip_keeps_chinese():
    text = dumps({"题": ["选项一"]})
    assert "题" in text
    assert loads(text) == {"题": ["选项一"]}
    assert loads("not json", default={}) == {}


def test_extract_json_from_llm_reply():
    reply = '好的，结果如下：\n```json\n{"a": 1, "b": [2]}\n```\n希望有帮助。'
    assert extract_json(reply) == {"a": 1, "b": [2]}
    assert extract_json("没有 JSON") is None
    assert extract_json('[{"x": 1}]', expected=dict) is None
    assert extract_json('{"x": 1}', expected=dict) == {"x": 1}


def test_utcnow_is_naive_utc():
    now = utcnow()
    assert now.tzinfo is None


def test_china_today_start_is_previous_utc_day_1600():
    start = china_today_start_utc()
    assert start.tzinfo is None
    assert (start.hour, start.minute, start.second) == (16, 0, 0)
    # UTC 16:00 对应中国时区次日 00:00
    tz8 = timezone(timedelta(hours=8))
    china_time = start.replace(tzinfo=timezone.utc).astimezone(tz8)
    assert (china_time.hour, china_time.minute) == (0, 0)
    assert china_time.date() == datetime.now(tz8).date()
