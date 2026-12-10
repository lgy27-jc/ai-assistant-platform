"""兼容入口：组合根已迁移到顶层 `composition/` 包。

保留本文件只是为了让早期按 README 写的 `from api.composition import ...` 不报错；
新代码请直接用 `composition.dependencies` / `composition.producers`。
"""

from composition.producers import build_grading_adapter, build_question_adapter

__all__ = ["build_llm", "build_question_adapter", "build_grading_adapter"]


def build_llm(settings=None):
    """兼容旧入口：返回统一配置的 LLM 实例。"""
    from shared.infrastructure.llm.factory import get_llm

    return get_llm(settings)
