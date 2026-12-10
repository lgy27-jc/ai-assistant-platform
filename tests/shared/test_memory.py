"""记忆存储单测。"""

from shared.infrastructure.memory import InMemoryStore


def test_set_get_delete():
    store = InMemoryStore()
    store.set("conv:1", "direction=后端开发")
    assert store.get("conv:1") == "direction=后端开发"
    store.delete("conv:1")
    assert store.get("conv:1") is None


def test_ttl_expires(monkeypatch):
    import shared.infrastructure.memory.in_memory as module

    clock = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])

    store = InMemoryStore()
    store.set("k", "v", ttl=5)
    assert store.get("k") == "v"
    clock[0] = 105.0
    assert store.get("k") is None


def test_clear():
    store = InMemoryStore()
    store.set("k", "v")
    store.clear()
    assert store.get("k") is None
