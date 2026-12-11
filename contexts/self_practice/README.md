# self_practice · 自主练习 / 章节考试 Agent

练习闭环的**用例编排者**。自己不直接出题、不直接判分，而是通过端口调用：

- `QuestionGenerationPort` → `contexts.exam_paper_generation`（出题生产者）
- `GradingPort` → `contexts.exam_grading`（批改生产者，由仕麒负责）

## 分层

```
contexts/self_practice/
├── domain/          # 纯规则 + PracticeRepositoryPort/DTO：配额、作答、100 分制、视图
├── application/     # PracticeService：只依赖 domain 端口，不 import ORM/SQLAlchemy
├── infrastructure/  # PracticeRepository + mappers：SQLAlchemy/ORM 映射与事务
└── interface/       # FastAPI 路由、请求 schema、composition 依赖装配
```

依赖方向：`interface → application → domain ← infrastructure`。
application 只依赖 `self_practice.domain`（含端口与仓储 DTO），infrastructure 实现仓储/映射；
`.importlinter` 新增 domain/application 禁止 ORM 的契约。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/practice/available-videos` | 该生已学完的视频（含 `contentMd/summary`） |
| POST | `/api/v1/practice/generate` | 发起自主练习 |
| POST | `/api/v1/practice/grade` | 提交判分 |
| POST | `/api/v1/practice/chapter-exam` | 发起章节考试 |
| GET | `/api/v1/practice/history` | 已提交记录，`sessionType` 可选 |
| GET | `/api/v1/practice/{practiceId}` | 回顾详情 |

统一响应 `{code,message,data,traceId}`，字段与 `docs/api-contract.md` §4 对齐。

## 关键业务规则

1. **出题上下文以请求 `courseDocument` 为准**（需求 FR-012/FR-016）。后端不再按视频
   读库拼接内容；`videos[].videoId` 用于会话归属、课程/章节解析与学情聚合。
   多视频合并在一次出题调用中完成，题目按视频轮转标注 `videoId`。
2. **先配额后出题**：练习每日 2 次、章节考试每日 1 次，按中国时区自然日计数；
   超限直接抛 `QuotaExceededError`（HTTP 429 / 42900），不调用 LLM。
   只有出题成功才落库，失败不占次数。
3. **题目重编号**：落库前统一改为 `{practiceId}-{两位序号}`。
4. **固定 100 分制**：用 `shared.common.util.scoring.allocate_points_for_types` 赋分；
   章节考试 20/5/1/1 → 2/8/10/10；缺代码题型时权重自动重分配。
5. **提交幂等**：已提交再次提交 → 409 / 40910；并发提交由
   `(practice_id, question_id)` 唯一约束兜底，同样转 40910。
6. **交卷与判分**：至少作答一题。空数组、全空选择、纯空白文本、全空代码填空等归一化后
   整卷为空时返回 400/40000。旧字段 `confirmBlank=true` 不再放行。校验在抢占提交锁之前完成，
   不写入作答，不影响学情，学生可补答后重新提交。部分漏答仍按单题 0 分处理。
   模型超时等可降级错误转人工复核；损坏快照返回 500/50000，不转人工。
7. **章节考试**：过滤空 `summary`，全空返回 40000「该章节暂无可考内容」；
   若视频在本地缓存中存在，会校验其 `chapterId/courseId` 归属。
8. **批改生产者未交付**：`composition.dependencies.grading_adapter_dep` 把
   `RuntimeError` 转成 50001，提交判分返回明确的 503；判分装配不再依赖出题端口。
9. **自主练习章节归属**：仅当请求的全部视频都命中本地缓存、章节 ID 非空白且一致时，
   才记录会话章节。否则保留题目自身的来源，无来源题只计入学情总体成绩。

## 与外部课程接口的关系

`接口清单.xlsx` 中的 mbz-edu 接口（`member/login`、`loginCredentials`、
`getMemberInfo`、`coursefront/getFrontCourseList`、`coursefront/getUsersCourseList`）
用于前端登录、课程树与「我的课程」展示。本领域**不直接调用**这些接口：

- 冻结 API 以 `studentId` + `videos[].videoId` / `courseDocument` 为输入；
- 课程选择、已购课程展示由前端完成，练习侧只消费 videoId 与视频内容；
- 视频正文/摘要在本地 `video.contentMd/summary`（教研预置）中，外部课程接口并不提供；
- 如后续需要后端代理「我的课程」，可在 `infrastructure/` 增加 `HttpClient` 适配器，
  但不应改变本领域现有 API 契约。

## 测试

```powershell
python -m pytest tests/self_practice -q
python -m ruff check contexts/self_practice tests/self_practice
lint-imports
```

测试用 `FakeQuestionGen` / `FakeGrading` 直接注入端口，不触网、不写开发库。
