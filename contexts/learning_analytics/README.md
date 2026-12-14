# 学情分析

`GET /api/v1/analytics/student/{studentId}` 返回 `profile`、`masteryTrend` 和 `weakPoints`，遵循 v1.5 学情契约。

**访问限制**　与练习接口共用同一套身份校验（`shared/infrastructure/auth/dependencies.py` 的 `get_identity` / `resolve_student_id`）：接受 `Authorization: Bearer <token>` 或 `token` 请求头，由后端反问码帮主确认身份。匿名 401/40100；路径 `studentId` 与 token 身份不一致 403/40300；一致 200。`studentId` 最终以 token 为准，客户端自报值只做一致性校验，不能被当作身份使用。口径见 `docs/api-contract.md` §3。

## 分层和降级

- interface 负责路由和依赖装配。application 的 AnalyticsService 通过 AnalyticsRepositoryPort 读取数据，选择最近活跃时间，再调用统计函数和报告构造函数。
- domain 计算统计量并排序。infrastructure 提供只读 SQL 查询和可替换的归因回调。
- 无薄弱章节或缺少有效反馈时不初始化模型。需要解释时才获取共享模型，一次请求至多尝试初始化一次。模型未配置、调用异常或无有效输出时返回 HTTP 200，保留统计并用模板建议。初始化阶段只处理 LLMUnavailableError。数据库错误不转为空画像。生产环境不切换假模型。

## 展示口径

- 只统计已提交会话中属于该学生、状态 auto、分数非空的作答。已判 0 分计入，manual、failed 和草稿排除。无有效样本时比率为 null。
- overallAccuracy 是有效题目中答对或达标的比例。subjectiveAverageScore 是有效论述和场景题逐题得分率的算术平均。两个字段均按 0～1 返回，页面显示百分比。
- 趋势按北京时间交卷日和章节汇总。题目来源章节优先，缺失、空串或全空白时回退到会话章节，标题随章节一起选取。两者都无效时该题只计总体。只在读取时判断，不回填历史记录。薄弱章默认低于 60%，最多三章，准确率相同时优先样本多的章节。
- 新建自主练习仅在全部请求视频均有缓存且章节明确、一致时推断会话章节。缺少证据时，无来源题只参与总体统计。历史会话的章节未回填或重算。
- courseCount 和 totalVideoCount 按关联课程与目录视频去重。学情不查询观看进度，completedVideoCount 在 v1.5 固定为 null，不展示完成率。
- lastActiveAt 取本人已交卷会话中最近作答与交卷时间的较晚者。仅有一项时取该项，两者都缺失时返回 null。待复核作答可更新活跃时间，但不计入成绩。

## 验证

运行 `python -B -m pytest tests/learning_analytics -p no:cacheprovider -ra`。集成用例依赖已合入的练习编排和真实批改适配器，使用固定题目、内存 SQLite 和模拟模型。K01 验证损坏快照返回 500/50000，会话仍可作答且没有写入作答记录。

运行 `python -B -m pytest tests/learning_analytics/integration/test_exam_and_practice.py` 核对 FR-038。模拟同章 10 个视频，只有单个代码块达到 15 个非空行才出代码题。27 题考试和 4 题练习分开回顾，共 31 条作答，1 条待复核。总体与章节正确率为 28/30，主观题逐题得分率均值为 6.6/7。
