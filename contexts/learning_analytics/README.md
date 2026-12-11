# 学情分析

`GET /api/v1/analytics/student/{studentId}` 通过公共路由加载器挂载，使用统一响应结构，`data` 包含 `profile`、`masteryTrend` 和 `weakPoints`。

- `infrastructure` 只读查询现有课程、会话与逐题成绩，并为薄弱章节生成建议。模型不可用时使用模板建议。
- `domain` 汇总有效成绩。练习草稿、待复核和失败成绩不进入正确率及均分，已判的 0 分照常计入。章节优先取题目来源，趋势按北京时间交卷日聚合。
- `application` 组装冻结的看板数据，`interface` 提供查询路由。

验证命令：`python -m pytest tests/learning_analytics`。测试使用内存 SQLite 和假模型。
