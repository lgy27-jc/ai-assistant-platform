"""通用工具（零外部依赖）。"""

from shared.common.util.concurrency import ParallelResult, parallel_map
from shared.common.util.date_util import china_now, china_today_start_utc, utcnow
from shared.common.util.id_util import new_id, new_uuid
from shared.common.util.json_util import dumps, extract_json, loads
from shared.common.util.scoring import allocate_points, allocate_points_for_types
from shared.common.util.string_util import (
    ensure_prefix,
    is_blank,
    mask_phone,
    normalize_whitespace,
    truncate,
)
from shared.common.util.time_util import parse_api_time, to_api_time, to_date_str

__all__ = [
    "utcnow",
    "china_now",
    "china_today_start_utc",
    "dumps",
    "loads",
    "extract_json",
    "is_blank",
    "normalize_whitespace",
    "truncate",
    "mask_phone",
    "ensure_prefix",
    "new_id",
    "new_uuid",
    "to_api_time",
    "to_date_str",
    "parse_api_time",
    "parallel_map",
    "ParallelResult",
    "allocate_points",
    "allocate_points_for_types",
]
