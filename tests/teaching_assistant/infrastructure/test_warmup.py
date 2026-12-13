"""首问预热：只在进程内跑一次，失败不抛。

背景：进程第一次提问要一次性付 25~31 秒（torch + BGE-M3 + LLM 客户端），
所以把它挪到「打开试用页之后」在后台做。这里的用例只锁两件容易写错的事：
**只跑一次**，以及**失败不能让页面打不开**。
"""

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
