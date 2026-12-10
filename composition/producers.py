"""跨上下文装配（组合根）：把出题 / 批改生产者的具体实现交给使用方。

为什么单独一个顶层包：
- `shared` 不能依赖 `contexts`（lint 强制）；
- `self_practice` 不能直接 import 生产者（上下文互相独立）；
- `api` 是最外层外壳，不适合被 context 反向 import。
因此把「知道所有实现」的代码放在 `composition`，它只被 `api` 与
`self_practice/interface/dependencies.py`（组合根）引用。

生产者交付契约（组员必须遵守）：
    class QuestionGenerationAdapter:
        def __init__(self, *, llm: LLMPort, settings: Settings) -> None: ...
    class GradingAdapter:
        def __init__(self, *, llm: LLMPort, settings: Settings) -> None: ...
"""

import importlib
from typing import Any

from contexts.self_practice.domain.ports import GradingPort, QuestionGenerationPort
from shared.infrastructure.config import Settings, get_settings
from shared.infrastructure.llm.factory import get_llm
from shared.infrastructure.llm.port import LLMPort

QUESTION_ADAPTER_MODULE = "contexts.exam_paper_generation.infrastructure.adapter"
QUESTION_ADAPTER_CLASS = "QuestionGenerationAdapter"
GRADING_ADAPTER_MODULE = "contexts.exam_grading.infrastructure.adapter"
GRADING_ADAPTER_CLASS = "GradingAdapter"


def _load_adapter(module_path: str, class_name: str, delivery_hint: str) -> type:
    try:
        module = importlib.import_module(module_path)
    except ModuleNotFoundError as exc:
        # 只有「目标模块/其父包本身不存在」才算未交付；内部缺依赖必须原样抛出。
        if exc.name and (exc.name == module_path or module_path.startswith(exc.name + ".")):
            raise RuntimeError(f"{delivery_hint} 尚未交付：{module_path}") from exc
        raise

    adapter_cls = getattr(module, class_name, None)
    if adapter_cls is None:
        raise RuntimeError(f"{module_path} 必须提供 {class_name}")
    return adapter_cls


def build_question_adapter(
    *,
    llm: LLMPort | None = None,
    settings: Settings | None = None,
) -> QuestionGenerationPort:
    """组装出题生产者；未交付时抛出可读错误，而不是静默返回 None。"""
    settings = settings or get_settings()
    adapter_cls = _load_adapter(
        QUESTION_ADAPTER_MODULE,
        QUESTION_ADAPTER_CLASS,
        "出题生产者（exam_paper_generation）",
    )
    return adapter_cls(llm=llm or get_llm(settings), settings=settings)


def build_grading_adapter(
    *,
    llm: LLMPort | None = None,
    settings: Settings | None = None,
) -> GradingPort:
    """组装批改生产者；未交付时抛出可读错误。"""
    settings = settings or get_settings()
    adapter_cls = _load_adapter(
        GRADING_ADAPTER_MODULE,
        GRADING_ADAPTER_CLASS,
        "批改生产者（exam_grading）",
    )
    return adapter_cls(llm=llm or get_llm(settings), settings=settings)


__all__: list[Any] = ["build_question_adapter", "build_grading_adapter"]
