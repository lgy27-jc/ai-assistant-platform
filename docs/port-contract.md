# 端口契约（冻结版 v1.5）

> 所有者：组长。定义方：`contracts/practice.py`。
> 使用方：`self_practice`（编排者）、`exam_paper_generation`（出题）、`exam_grading`（批改）。
> 变更流程：提 issue → 组长确认 → 同步志豪/仕麒 → 改 `contracts/practice.py` + 本文件 + 契约测试。

## 1. 谁定义、谁实现

| 端口 | 定义 | 实现 | 调用方 |
|---|---|---|---|
| `QuestionGenerationPort` | contracts.practice | `exam_paper_generation.infrastructure.adapter.QuestionGenerationAdapter` | self_practice.application |
| `GradingPort` | contracts.practice | `exam_grading.infrastructure.adapter.GradingAdapter` | self_practice.application |

生产者**只允许** import `shared` 与 `contracts.practice`，
不得 import 其他上下文（`lint-imports` 的 `bounded-contexts-are-independent` 契约会拦）。

## 2. 适配器构造签名（组合根依赖）

两个 Adapter 必须提供**关键字参数**构造：

```python
class QuestionGenerationAdapter:
    def __init__(self, *, llm: LLMPort, settings: Settings) -> None: ...

class GradingAdapter:
    def __init__(self, *, llm: LLMPort, settings: Settings) -> None: ...
```

原因：`composition/producers.py` 统一以 `Adapter(llm=..., settings=...)` 组装；
测试时只要 `app.dependency_overrides[llm_dep]` 就能换成 `FakeLLMAdapter`。

## 3. Question 字段

| 字段 | 类型 | 规则 |
|---|---|---|
| `id` | str | 单次返回内唯一；练习落库前重编号为 `{practiceId}-{两位序号}` |
| `type` | `indefinite / essay / code / scenario` | 与 API、DB 同一套取值 |
| `stem` | str | 题干；scenario 题也要有 |
| `options` | list[Option(label,text)] | 仅 indefinite；4 个选项，label 为 A-D |
| `code` | str \| None | 仅 code；用 `___(1)___` 占位 |
| `blanks` | int | 仅 code；与占位数一致 |
| `scenario` | str \| None | 仅 scenario；情境描述 |
| `referenceAnswer` | Any | 选择=0 基下标**升序**数组；代码=逐空答案数组；论述/场景=要点文本 |
| `explanation` | str | 解析，提交后返回，出题时不返回给前端 |
| `points` | float | 100 分制下该题满分；出题填 0，由练习编排者用共享分配器赋值 |
| `videoId` | str \| None | 题目来源视频，可为空；v1.5 不要求按视频并行，也不强制来源 |

## 4. GradeResult 字段

| 字段 | 类型 | 规则 |
|---|---|---|
| `questionId` | str | 与 Question.id 一致 |
| `isCorrect` | bool | 由批改领域判定（部分分/及格线由仕麒定义） |
| `score` | float \| None | [0, maxScore]，批改失败可为 None |
| `maxScore` | float | **必须等于 Question.points**（shared 分配器给出的 100 分制分值） |
| `feedback` | str | 面向学生的反馈；不能为空串时给「正确/需改进」 |
| `needsManualReview` | bool | LLM 批改失败/超时时 True，练习侧落库并置 `gradingStatus=manual` |
| `reference` | Any \| None | 可选快照；练习侧展示以 Question.referenceAnswer 为准 |

## 5. 固定 100 分制（shared 统一策略）

**总分与题型权重由组长在 shared 定义**（`shared/common/util/scoring.py`）：

- 总分固定 **100**；
- 权重：选择 40% / 论述 40% / 代码 10% / 场景 10%；
- 缺题型（如无代码块跳过 code）时，权重在实际出现的题型间**按比例重分配**，总和仍 100；
- 题型内每题按分四舍五入到 0.01，最后一题吸收余数，保证题型小计精确；
- 章节考试 20/5/1/1 → 2/8/10/10，总分 100。

分工：

| 角色 | 负责 |
|---|---|
| 出题（exam_paper_generation） | 只出题，不负责分值；`Question.points` 填 0 |
| 练习（self_practice） | 落库前调用 `allocate_points_for_types` 写 `Question.points` / `practice_question.points` |
| 批改（exam_grading） | 按 `Question.points` 给分，`GradeResult.maxScore == points`；判定 `isCorrect` |
| 汇总（self_practice） | `totalScore = Σscore`、`fullScore = ΣmaxScore = 100` |

判分算法（客观题比对、代码逐空、LLM rubric）由仕麒在 `exam_grading` 内实现并写测试；
练习侧不重算、不改分。

## 6. 出题失败 / 降级语义

| 场景 | 约定 |
|---|---|
| 多视频练习 | v1.5 起**单次合并调用** `generate_by_video`，不要求逐视频并行；`videos` 仅传元数据 |
| 出题内容 | 服务端有 `video.contentMd` 缓存则优先，否则用前端 `courseDocument`；两者都缺失则 400 |
| 单个视频内容为空 | 不单独跳过；在 `warnings` 记「无 contentMd 缓存，使用 courseDocument 兜底」 |
| 章节考试 | 一次调用，**只支持单章节**；摘要全空返回 `BadRequestError("该章节暂无可考内容")`；题量不足 503 |
| LLM 返回非 JSON | 生产者内部重试一次；仍失败则该题丢弃并记日志（ACC-012） |
| 全部出题失败 | 抛 `LLMUnavailableError`，返回 503，不创建 practice 记录、不扣配额 |

## 7. 练习侧（self_practice）必须遵守

1. **配额先于出题**：校验 `PRACTICE_DAILY_LIMIT / CHAPTER_EXAM_DAILY_LIMIT`（`china_today_start_utc()` 边界），超限抛 `QuotaExceededError`，不调用 LLM。
2. **出题成功才落库**：避免失败请求占用当日次数；失败不扣次数。
3. **重编号**：收到题目后统一改为 `{practiceId}-{n:02d}`，再写 `practice_question`。
4. **提交幂等**：`practice_answer` 有 `(practice_id, question_id)` 唯一约束；重复提交返回 `DuplicateSubmitError`（40910）。
5. **批改状态**：`needsManualReview=True` → `grading_status='manual'`，`is_correct=False`，分数置空。
6. **分值**：落库前用 `allocate_points_for_types` 赋值；校验 `GradeResult.maxScore == Question.points`，
   不一致按 `BadRequestError`/日志告警处理。
7. **判分结果**：直接使用批改领域返回的 `isCorrect/score`，练习侧不设阈值、不重算。
8. **提交锁**：并发提交先原子抢占 `in_progress -> submitting`（失败 40910）；
   成功置 `submitted`，失败/超时回 `in_progress`；`submitting` 不对外暴露。
   lease 为 `Settings.submit_lock_timeout_seconds`（默认 600 秒）；活跃请求不得被自动重试
   覆盖，超时回收后旧请求写回前必须再次校验 `submit_started_at`/状态。
9. **空答**：`answers` 字段必须提供；普通作答至少 1 条；`answers=[]` 或归一化后
   全部为空（空串/空数组/全空代码填空）均按整卷空答处理，返回 400/40000，不抢占提交锁、不批改、不写入作答；
   部分漏答仍正常交卷。

## 8. 契约测试（组长维护，随交付自动生效）

- `tests/api/test_member_workflows.py::test_producer_composition_is_delivery_proof`
- `test_producer_dependency_uses_injected_llm`：证明依赖注入链路可用
- 交付后补：`isinstance(adapter, QuestionGenerationPort)` / `GradingPort`（Protocol 已 `runtime_checkable`）

## 9. 变更记录

| 版本 | 变更 |
|---|---|
| v1.0 | 初版：四题型、Question/GradeResult |
| v1.1 | 增加 `points` / `maxScore` / `needsManualReview`；明确 ID 重编号、失败语义、判分口径、注入签名 |
| v1.2 | 对齐需求：明确 `reference` 文本与 `referenceAnswer` 结构化答案并存 |
| v1.3 | 尝试把分值策略归还批改领域（已废弃） |
| v1.4 | 固定 100 分制回到 shared：`Settings.total_score/score_weights` + `allocate_points_for_types`；`Question.points` 由 practice 赋值，`GradeResult.maxScore` 必须等于 points |
| v1.5 | 单次合并出题（不按视频并行）；contentMd→courseDocument 兜底；重复提交统一 40910；新增提交锁/空答规则 |