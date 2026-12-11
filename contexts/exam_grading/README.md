# 智能批改

章节考试和自主练习通过 `GradingPort.grade(*, practiceId, question, answer)` 调用同一适配器。`composition` 会加载 `infrastructure/adapter.py` 中的 `GradingAdapter(*, llm, settings)`。

- `domain/scoring.py` 实现选择题集合判等、代码逐空匹配与分数换算。
- `infrastructure/adapter.py` 接入共享 LLM 和结构化校验，按本题 `Question.points` 返回分数。主观题以本题满分的 60% 为达标线。
- 正式漏答得 0 分。主观题模型最终失败时返回 `needsManualReview=true`、`score=null`，由练习模块持久化。

## 答案与错误口径

- 代码填空逐空去首尾空白。参考答案与作答都不含引号时，只将全角圆括号、方括号、花括号和分号折叠为对应 ASCII 符号。无引号、无注释的单行 Python 表达式允许参考答案或作答任一侧多一个尾分号。例如 `len(arr);` 和 `len（arr）` 等价。双分号、赋值语句不做尾分号兼容。内部空白、大小写、尾逗号和带引号的内容保持原样。
- 主观题参考答案支持非空文本或非空字符串列表，列表按编号分行，完整传给模型并用于结果展示。
- 非法作答格式返回参数错误。服务端分值、参考答案或空位配置异常时返回内部错误，并记录练习 ID、题目 ID 和字段名。

## 联调边界

- 只有模型调用和结构化输出校验处做单题降级。快照校验和换分错误不在这段捕获范围内。请求日志通过 `traceId`、`practiceId`、`questionId` 关联，不打印原始作答。
- 模型不可用或输出无效时标记待复核。调用中抛出的 BadRequestError 和 InternalError 分别向上返回 400 和 500。提交方释放锁，不保存部分成绩，允许重新交卷。K01 单独覆盖提交前的快照损坏。
- 交卷时按需加载模型。选择题与代码填空无密钥也能判分，整卷空答仍返回 400。主观题有作答但模型不可用时标记待复核。出题端的模型依赖保持不变。
- 练习侧使用原始快照生成展示文本。保留完整参考要点，不在判分前裁剪。

验证命令：`python -m pytest tests/exam_grading`。
