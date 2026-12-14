"""首问预热：只在进程内跑一次，失败不抛，状态可查。

背景：进程第一次提问要一次性付 20~90 秒（torch + BGE-M3 + LLM 客户端），
所以把它挪到「打开试用页之后」在后台做。这里的用例锁四件容易写错的事：
**只跑一次**、**失败不能让页面打不开**、**后台触发不阻塞**、**状态四态可达**。
"""

import threading
import time

from contexts.teaching_assistant.infrastructure import warmup
from shared.infrastructure.config import Settings


class _FakeEmbeddings:
    def __init__(self, calls: list[str]) -> None:
        self._calls = calls

    def embed_query(self, text: str) -> list[float]:
        self._calls.append(f"embed:{text}")
        return [0.0]


def _patch(monkeypatch, calls: list[str]) -> None:
    monkeypatch.setattr(warmup, "get_embeddings", lambda s: _FakeEmbeddings(calls))
    monkeypatch.setattr(
        warmup,
        "search_similar",
        lambda base, query, **kwargs: calls.append(f"search:{base}") or [],
    )


def test_warm_up_loads_model_and_every_collection_once(monkeypatch):
    """模型要加载，且 7 个集合都要查一遍。

    只查一个不够：第一问是 7 个集合全查，剩下 6 个的首次 load 仍会掉回第一问。
    """
    warmup.reset_warm_up_state()
    calls: list[str] = []
    _patch(monkeypatch, calls)
    settings = Settings(teaching_collection="teaching_assistant_chunks")

    assert warmup.warm_up(settings) is True

    assert sum(1 for c in calls if c.startswith("embed:")) == 1
    searched = [c for c in calls if c.startswith("search:")]
    assert len(searched) == len(warmup.collection_bases(settings))


def test_warm_up_is_idempotent(monkeypatch):
    """第二、第三个页面不能重复加载模型——那才会真把内存吃爆。"""
    warmup.reset_warm_up_state()
    calls: list[str] = []
    _patch(monkeypatch, calls)
    settings = Settings(teaching_collection="teaching_assistant_chunks")

    warmup.warm_up(settings)
    after_first = len(calls)

    assert warmup.warm_up(settings) is False
    assert len(calls) == after_first


def test_warm_up_swallows_errors(monkeypatch):
    """预热失败只能记日志：它只是提前付钱，不能连页面一起拖垮。"""
    warmup.reset_warm_up_state()
    monkeypatch.setattr(
        warmup,
        "get_embeddings",
        lambda s: (_ for _ in ()).throw(RuntimeError("模型文件缺失")),
    )

    assert warmup.warm_up(Settings(teaching_collection="x")) is True
    # 失败也算跑过：否则每次开页面都要重试一遍 20 秒的死路
    assert warmup.warm_up(Settings(teaching_collection="x")) is False


def test_status_moves_idle_running_done(monkeypatch):
    """页面靠 `status()` 判断能不能放开输入框，四态必须真的走到。"""
    warmup.reset_warm_up_state()
    assert warmup.status()["status"] == "idle"
    assert warmup.status()["elapsedSeconds"] is None

    _patch(monkeypatch, [])
    warmup.warm_up(Settings(teaching_collection="x"))

    state = warmup.status()
    assert state["status"] == "done"
    # 跑完之后要给一个确定的耗时，页面的"已 N 秒"才不会继续涨
    assert isinstance(state["elapsedSeconds"], float)
    assert state["error"] is None


def test_status_reports_failure_instead_of_hanging(monkeypatch):
    """失败要能看出来：页面据此放开输入框并提示"第一问会当场加载"。"""
    warmup.reset_warm_up_state()
    monkeypatch.setattr(
        warmup,
        "get_embeddings",
        lambda s: (_ for _ in ()).throw(RuntimeError("模型文件缺失")),
    )

    warmup.warm_up(Settings(teaching_collection="x"))

    state = warmup.status()
    assert state["status"] == "failed"
    assert "模型文件缺失" in str(state["error"])


def test_start_warm_up_returns_before_loading_finishes(monkeypatch):
    """后台触发必须立刻返回。

    页面打开时会立刻开始轮询，如果 `start_warm_up` 阻塞到加载完，
    轮询会排在它后面，用户看到的还是"点了没反应"。
    """
    warmup.reset_warm_up_state()
    release = threading.Event()
    started = threading.Event()

    def slow_embed(text: str) -> list[float]:
        started.set()
        release.wait(5)
        return [0.0]

    class _Slow:
        def embed_query(self, text: str) -> list[float]:
            return slow_embed(text)

    monkeypatch.setattr(warmup, "get_embeddings", lambda s: _Slow())
    monkeypatch.setattr(warmup, "search_similar", lambda *a, **k: [])

    t0 = time.monotonic()
    assert warmup.start_warm_up(Settings(teaching_collection="x")) is True
    assert time.monotonic() - t0 < 1.0  # 没等加载就返回了

    assert started.wait(5)  # 后台线程确实跑起来了
    assert warmup.status()["status"] == "running"
    # 加载中再触发一次不能再开一个线程（否则模型会被并发加载多份）
    assert warmup.start_warm_up(Settings(teaching_collection="x")) is False

    release.set()
    deadline = time.monotonic() + 5
    while warmup.status()["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.02)
    assert warmup.status()["status"] == "done"
