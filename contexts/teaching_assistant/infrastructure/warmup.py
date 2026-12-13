"""首问冷启动预热：把模型与向量库的首次加载从「第一问」挪到「打开页面」。

**为什么需要**（12-12 实测，独立进程）：
    进程内第一次提问要一次性付掉
    `import torch 3.9s + 加载 BGE-M3 16~20s + 建 LLM 客户端 3.2s ≈ 25~31s`，
    磁盘冷、或杀软在扫 2.3GB 权重文件时会变长（实测用户侧 1~2 分钟）。
    这之后每问只要 2~3 秒，所以它不是"检索慢"，是一次性初始化。
    把这段挂在第一问上的代价是：用户看到一个转圈，分不清是"在算"还是"卡死了"。

**为什么挂在 `GET /ui` 而不是应用启动**：
1. 启动预热要改 `api/main.py`，那是公共层，不是本模块能动的；
2. 本地开发经常只是起个服务看看，不该无条件吃 2.3GB 内存。
   打开试用页说明有人真要用，这时候预热最划算。

**代价（必须知道）**：
只要点开试用页就占约 2.3GB 内存 + 20 秒 CPU，即使只是点开看一眼。
换掉它的条件很简单：把预热移到应用启动，就变成"起服务时付、只付一次"，
但要改公共层。

失败不抛：预热只是提前付钱，真出错留给第一问暴露，页面不该因此打不开。
"""

import logging
import threading

from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.embeddings import get_embeddings
from shared.infrastructure.vectorstore import search_similar

from .catalog import collection_bases

logger = logging.getLogger(__name__)

# 预热用的查询串。内容无所谓，只要能让向量模型和每个集合都真跑一次。
_WARM_QUERY = "预热"

# 进程内只跑一次。三态而非布尔：`running` 期间重复打开页面直接返回，
# 避免同一个模型被并发加载三份（那才是真的吃内存）。
_IDLE, _RUNNING, _DONE = "idle", "running", "done"
_state = _IDLE
_lock = threading.Lock()


def warm_up(settings: Settings | None = None) -> bool:
    """执行一次预热；返回本次是否真的做了工作（已在预热/已预热完 → False）。"""
    global _state
    with _lock:
        if _state != _IDLE:
            return False
        _state = _RUNNING
    try:
        _load(settings or get_settings())
    except Exception:  # noqa: BLE001 - 预热失败不影响页面与第一问
        logger.warning("助教预热失败，第一问会重新加载一遍", exc_info=True)
    finally:
        with _lock:
            _state = _DONE
    return True


def reset_warm_up_state() -> None:
    """测试用：把状态复位，避免用例之间互相影响。"""
    global _state
    with _lock:
        _state = _IDLE


def _load(settings: Settings) -> None:
    get_embeddings(settings).embed_query(_WARM_QUERY)
    # 逐个集合查一次：既加载向量库文件，也让每个集合的 load 在后台完成。
    # 只查一个集合不够——第一问是 7 个集合全查，其余 6 个的首次 load 仍会落到第一问。
    for base in collection_bases(settings):
        search_similar(
            base, _WARM_QUERY, settings=settings, top_k=1, score_threshold=0.5
        )
