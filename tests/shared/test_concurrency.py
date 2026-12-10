"""并行执行：保序、部分失败、超时、contextvars 传播。"""

import time

from shared.common.util.concurrency import parallel_map
from shared.infrastructure.observability.tracing import trace_id


def test_order_is_preserved():
    result = parallel_map([1, 2, 3], lambda value: value * 2)
    assert result.results == [2, 4, 6]
    assert result.errors == []


def test_single_failure_is_collected():
    def worker(value: int) -> int:
        if value == 2:
            raise ValueError("boom")
        return value

    result = parallel_map([1, 2, 3], worker)
    assert result.results == [1, 3]
    assert [item for item, _ in result.errors] == [2]


def test_contextvar_is_propagated_to_workers():
    token = trace_id.set("t-parallel")
    try:
        result = parallel_map([1, 2, 3], lambda _: trace_id.get())
    finally:
        trace_id.reset(token)
    assert result.results == ["t-parallel"] * 3


def test_timeout_marks_timed_out():
    result = parallel_map([1, 2], lambda _: time.sleep(0.2), timeout=0.01)
    assert result.timed_out is True
