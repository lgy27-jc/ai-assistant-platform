"""受控并发：多视频并行出题、批量批改都用它（需求 13.1 / 11.4）。

- 保留输入顺序返回结果；
- 单个任务异常不会影响其它任务（默认收集到 errors）；
- 总体超时后取消未开始的任务（**线程无法强杀**，已在跑的任务会继续到结束）；
- 自动传播 `contextvars`（traceId 不丢）。
"""

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FuturesTimeoutError
from contextvars import copy_context
from dataclasses import dataclass, field
from typing import Any, Generic, TypeVar

T = TypeVar("T")
R = TypeVar("R")


@dataclass
class ParallelResult(Generic[R]):
    """并行执行结果：成功结果（保持输入顺序）+ 失败项 + 是否超时。"""

    results: list[R] = field(default_factory=list)
    errors: list[tuple[Any, BaseException]] = field(default_factory=list)
    timed_out: bool = False

    @property
    def total(self) -> int:
        return len(self.results) + len(self.errors)

    @property
    def failed_items(self) -> list[Any]:
        return [item for item, _ in self.errors]


def parallel_map(
    items: Iterable[T],
    func: Callable[[T], R],
    *,
    max_workers: int | None = None,
    timeout: float | None = None,
    on_error: str = "collect",
) -> ParallelResult[R]:
    """并行执行 `func(item)`。

    :param timeout: 总体超时（秒）；超时后返回已完成的结果并标记 `timed_out`。
    :param on_error: `collect`（默认，收集到 errors）/ `raise`（首个异常直接抛出）。
    """
    item_list = list(items)
    result: ParallelResult[R] = ParallelResult()
    if not item_list:
        return result

    if len(item_list) == 1:
        item = item_list[0]
        try:
            result.results.append(func(item))
        except Exception as exc:  # noqa: BLE001 - 由调用方决定降级策略
            if on_error == "raise":
                raise
            result.errors.append((item, exc))
        return result

    workers = max_workers or min(8, len(item_list))
    executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="parallel")
    futures = {}
    try:
        for index, item in enumerate(item_list):
            context = copy_context()
            futures[executor.submit(context.run, func, item)] = (index, item)

        ordered: dict[int, R] = {}
        try:
            for future in as_completed(futures, timeout=timeout):
                index, item = futures[future]
                try:
                    ordered[index] = future.result()
                except Exception as exc:  # noqa: BLE001
                    if on_error == "raise":
                        raise
                    result.errors.append((item, exc))
        except FuturesTimeoutError:
            result.timed_out = True
            for future in futures:
                future.cancel()
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    result.results = [ordered[index] for index in sorted(ordered)]
    return result
