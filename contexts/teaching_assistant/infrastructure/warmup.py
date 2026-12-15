"""首问冷启动预热：把模型与向量库的首次加载从「第一问」挪到「服务启动 / 打开页面」。

**为什么需要**（12-12 / 12-13 实测，独立进程）：
    进程内第一次提问要一次性付掉「import torch + transformers ≈ 9s，加载 BGE-M3
    权重 2~20s（取决于磁盘是否已缓存），建 LLM 客户端 ≈ 3s」。
    这之后每问只要 1.7~3 秒，所以它不是"检索慢"，是一次性初始化。
    把这段挂在第一问上的代价是：用户看到一个转圈，分不清是"在算"还是"卡死了"。

**什么时候触发**：
1. **服务启动**（首选）：`api/main.py` 的 lifespan 按配置开关
   `TEACHING_WARMUP_ON_STARTUP=true` 调用 `start_warm_up()`。默认关闭——本地开发
   经常只是起个服务看看，不该无条件吃内存；打开后启动即在后台加载，用户登录完
   直接提问，不再等模型加载。
2. **打开页面 / 查询状态**（兜底）：`GET /ui` 与 `GET /warmup` 在空闲时顺手触发。
   开关没开、或服务启动时模块还没就绪，用户真要用页面时仍会预热。

**为什么还要能查状态**（`GET /warmup`）：
    预热是后台线程，冷盘加载要 20~90 秒。页面首次进入时只静默查一次，用户可以直接
    输入、查看历史；只有提交首问时仍未就绪，才显示「正在准备课件…」并约每秒复查，
    就绪后再发出原问题——把"莫名卡住"变成"看得见的准备中"。
    **这只改善感受，不减少总耗时**，真要减只能挪到启动。
    预热失败、状态查询失败或超时（单次 5 秒）、等待满 10 分钟时，页面转由正常问答
    接口处理，不会把输入框永久卡住。

**代价（必须知道）**：
启动预热时只要服务起来就占约 0.75GB 内存 + 20 秒 CPU，即使没人用；所以默认关闭，
由本地 `.env` 显式打开。`GET /ui` 兜底路径则是点开试用页才占同样的资源。

失败不抛：预热只是提前付钱，真出错留给第一问暴露，页面不该因此打不开。
"""

import logging
import threading
import time

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.vectorstore import search_similar

from .catalog import collection_bases

logger = logging.getLogger(__name__)

# 预热用的查询串。内容无所谓，只要能让向量模型和每个集合都真跑一次。
_WARM_QUERY = "预热"

# 进程内只跑一次。四态而非布尔：`running` 期间重复触发直接返回，
# 避免同一个模型被并发加载三份（那才是真的吃内存）。
_IDLE, _RUNNING, _DONE, _FAILED = "idle", "running", "done", "failed"
_state = _IDLE
_error: str | None = None
_started_at: float | None = None
_finished_at: float | None = None
_lock = threading.Lock()


def start_warm_up(settings: Settings | None = None) -> bool:
    """非阻塞触发：立刻返回，加载放后台线程。

    页面用它，因为阻塞 60 秒的请求会让浏览器一直转圈，正是要避免的现象。
    """
    if not _claim():
        return False
    thread = threading.Thread(
        target=_run,
        args=(settings or get_settings(),),
        name="teaching-warmup",
        daemon=True,
    )
    thread.start()
    return True


def warm_up(settings: Settings | None = None) -> bool:
    """同步执行一次预热；返回本次是否真的做了工作。

    测试与脚本用它：要的是确定性的"跑完了"，不是"排上了"。
    """
    if not _claim():
        return False
    _run(settings or get_settings())
    return True


def status() -> dict[str, object]:
    """当前预热状态，给页面轮询用。

    `elapsedSeconds` 是"已经开始多久"，不是"还剩多久"：不给假 ETA，
    冷盘和热盘的差异能到 5 倍，估出来的剩余时间只会误导人。
    """
    with _lock:
        state = _state
        error = _error
        started = _started_at
        finished = _finished_at
    elapsed = None
    if started is not None:
        elapsed = round((finished if finished is not None else time.monotonic()) - started, 1)
    return {"status": state, "elapsedSeconds": elapsed, "error": error}


def reset_warm_up_state() -> None:
    """测试用：把状态复位，避免用例之间互相影响。"""
    global _state, _error, _started_at, _finished_at
    with _lock:
        _state = _IDLE
        _error = None
        _started_at = None
        _finished_at = None


def _claim() -> bool:
    """抢占一次执行权；已在跑或已跑完都返回 False。"""
    global _state, _error, _started_at, _finished_at
    with _lock:
        if _state != _IDLE:
            return False
        _state = _RUNNING
        _error = None
        _started_at = time.monotonic()
        _finished_at = None
        return True


def _run(settings: Settings) -> None:
    global _state, _error, _finished_at
    began = time.monotonic()
    failed = False
    try:
        _load(settings)
    except Exception as exc:  # noqa: BLE001 - 预热失败不影响页面与第一问
        failed = True
        _error = f"{type(exc).__name__}: {exc}"
        logger.warning("助教预热失败，第一问会重新加载一遍", exc_info=True)
    finally:
        with _lock:
            _state = _FAILED if failed else _DONE
            _finished_at = time.monotonic()
    # 这行日志是唯一能在用户机器上确认"到底花了多久"的证据（用户侧比开发机慢数倍）
    logger.info("助教预热%s，用时 %.1fs", "失败" if failed else "完成", time.monotonic() - began)


def _load(settings: Settings) -> None:
    get_embeddings(settings).embed_query(_WARM_QUERY)
    # 逐个集合查一次：既加载向量库文件，也让每个集合的 load 在后台完成。
    # 只查一个集合不够——第一问是 7 个集合全查，其余 6 个的首次 load 仍会落到第一问。
    for base in collection_bases(settings):
        search_similar(
            base, _WARM_QUERY, settings=settings, top_k=1, score_threshold=0.5
        )
