# 智能批改

章节考试和自主练习通过 `GradingPort.grade(*, practiceId, question, answer)` 调用同一适配器。`composition` 会加载 `infrastructure/adapter.py` 中的 `GradingAdapter(*, llm, settings)`。

- `domain/scoring.py` 实现选择题集合判等、代码逐空匹配与分数换算。
- `infrastructure/adapter.py` 接入共享 LLM 和结构化校验，按本题 `Question.points` 返回分数。主观题以本题满分的 60% 为达标线。
- 正式漏答得 0 分。主观题模型最终失败时返回 `needsManualReview=true`、`score=null`，由练习模块持久化。

验证命令：`python -m pytest tests/exam_grading`。
