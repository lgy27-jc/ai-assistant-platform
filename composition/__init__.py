"""跨上下文组合根（唯一知道具体生产者实现的地方）。"""

from composition.dependencies import grading_adapter_dep, question_adapter_dep
from composition.producers import build_grading_adapter, build_question_adapter

__all__ = [
    "build_question_adapter",
    "build_grading_adapter",
    "question_adapter_dep",
    "grading_adapter_dep",
]
