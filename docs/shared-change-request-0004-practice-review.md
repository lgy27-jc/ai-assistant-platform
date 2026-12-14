# 共享层变更申请：`practice_review` 与迁移 `0004`

- 提交人：仕麒（自动化代理协作）
- 日期：2026-12-13（2026-12-14 更新：已获批）
- 状态：**已获组长批准（2026-12-14）**，批准范围见第 8 节；变更已随 `9e6f168` 推送到 `first-merge`
- 依据：`CONTRIBUTING.md` L33（PR 不得擅改 `shared`/模型）、L52–55（公共层由组长维护，变更需组长同意并 @ 依赖方）

## 1. 申请内容

在 `shared/infrastructure/db/models/` 下新增一张审计表模型与对应迁移，用于 P4「补评」：

| 文件 | 变更 |
| --- | --- |
| `shared/infrastructure/db/models/practice_review.py` | 新增，33 行 |
| `shared/infrastructure/db/models/__init__.py` | +2 行（import 与 `__all__` 注册） |
| `alembic/versions/0004_practice_review.py` | 新增迁移，`down_revision = 0003_rubric_result` |

合计：`shared/` 2 文件 +35 行；`business.py` **未改动**（`git diff 86df6f7 cd4862d -- shared/infrastructure/db/models/business.py` 为空）。

## 2. 表结构

`practice_review`，13 列，无外键：

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `review_id` | VARCHAR(64) PK | 记录主键 |
| `operation_id` | VARCHAR(64) + UNIQUE `uq_practice_review_operation` | 幂等键，防止重复补评 |
| `answer_id` | VARCHAR(64)，索引 `ix_practice_review_answer_id` | 被补评的作答 |
| `practice_id` | VARCHAR(64)，索引 `ix_practice_review_practice_id` | 所属会话 |
| `question_id` | VARCHAR(64) | 题目 |
| `reviewer` | VARCHAR(64) | 操作人自报标识 |
| `host_user` | VARCHAR(64) | 执行环境账号 |
| `score_before` | NUMERIC(6,2) NULL | 补评前分数 |
| `score_after` | NUMERIC(6,2) NOT NULL | 补评后分数 |
| `status_before` / `status_after` | VARCHAR(16) | 补评前后 `grading_status` |
| `reason` | TEXT | 补分原因 |
| `reviewed_at` | DATETIME | 操作时间 |

索引与约束与模型声明一致（迁移与模型已对齐，不存在“模型多一个索引、迁移没有”的漂移）。

## 3. 影响面

### 3.1 代码引用面（仅 P4）

全仓引用只有四处：模型文件、迁移文件、`scripts/regrade.py`、测试与验收证据。**没有任何 context 读这张表**；学情读的是 `practice_answer` / `practice_session`。

### 3.2 schema 影响

- 开发/测试：`Base.metadata.create_all` 会建表；
- 部署：任何 `alembic upgrade head` 会建表；
- **表不存在时的行为**：只有 `scripts/regrade.py` 失败（`practice_review` 不存在），练习、交卷、批改、历史、学情全部不受影响——因为没有外键、也没有其它查询引用它。

### 3.3 数据写入影响（比表本身更重要）

`regrade` 在**同一事务**内写三处：

1. `practice_answer.score / is_correct / grading_status`；
2. `practice_session.total_score / correct_count`（复用 `summarize_grades`）；
3. `practice_review` 审计行。

因此**执行补评会改变学情聚合、历史列表与回顾页的读数**。这不是新增表带来的，而是补评语义本身；风险由「谁能执行」控制，见第 5 节。

### 3.4 测试影响

`tests/shared/test_db_models.py::test_all_tables_registered` 使用子集断言
（`assert expected <= set(Base.metadata.tables)`），新增表不会让它失败；已实测全仓 472 项通过。

## 4. 迁移号占用通报

**`0004` 已被占用，请从 `0005` 起编号。**

| 分支 | 迁移版本 |
| --- | --- |
| `first-merge`（`9e6f168`）、`first-merge-lzh`（`bb2d621`） | 0001–0004 |
| `main`、`tea-merge`、`sale-merge`、`feature/teaching-assistant-agent` | 0001–0003 |

基于 `0003` 新建 `0004_xxx` 会在下次合并产生双 head / revision 冲突。若需要新增迁移，请先合并本变更，再从 `0004_practice_review` 之后续号。

## 5. CLI 权限边界

补评只以**受控命令**形式提供，**不暴露 HTTP 接口**，也不进入前端：

```powershell
python -m scripts.regrade --practice-id <id> --question-id <id> \
    --score <0..满分> --reviewer <自报标识> --reason <原因> [--operation-id <幂等键>]
```

约束：

| 项 | 规则 |
| --- | --- |
| 执行环境 | 仅受控运维/维护环境；命令权限由操作系统权限控制，一期不提供应用层鉴权 |
| 身份记录 | `reviewer` 为操作人自报标识，`host_user` 为执行环境账号（`getpass.getuser()`），二者同时入库；一期身份保证范围见 `docs/identity-authorization-adr.md` |
| 前置校验 | 练习必须已交卷；题目必须为 `manual` 且 `score` 为空；`0 <= score <= maxScore`；`reviewer` 与 `reason` 必填 |
| 幂等 | `operation_id` 唯一；重放返回 `duplicate` 不改分；复用到其他题目直接拒绝；并发撞唯一约束时回滚并按重复处理 |
| 事务 | 改分、会话汇总、审计同事务提交；任一步失败整体回滚 |
| 建议运维要求 | 维护窗口执行、执行前备份数据库、保留命令 stdout 与操作编号，便于与成绩变更台账对应 |

## 6. 回退方案

1. 代码：`git revert cd4862d`（或仅回退 `shared/` 两处 + `0004` + `scripts/regrade.py` + 测试）；
2. 数据库：`alembic downgrade 0003` 删除 `practice_review` 表——**该表的审计记录会一并丢失**，回退前需导出；
3. 推送：远端 `first-merge` 已包含该提交，回退后需再推一次才能恢复合规；
4. 回退影响：补评能力回到「没有出口」，`manual` 题目仍永久空分。

## 7. 审批

- [x] 同意在 `shared/infrastructure/db/models/` 新增 `practice_review`（含 `__init__` 注册）与迁移 `0004`；
- [x] 确认 `0004` 占用，并通知其他人从 `0005` 起编号；
- [ ] 确认补评命令的权限边界（仅受控环境、`reviewer` 自报 + `host_user` 记录、幂等与事务规则）——不在本次批准范围，另行确认。

同时 @ 依赖方：志豪（交卷/历史读取同一批成绩字段）、仕麒（学情聚合会随补评变化）。

## 8. 批准记录

| 项 | 内容 |
| --- | --- |
| 批准日期 | 2026-12-14 |
| 批准人 | 组长 |
| 批准范围 | ① `shared/infrastructure/db/models/practice_review.py` 及 `__init__` 注册；② 迁移 `0004_practice_review`（占用 0004，后续从 0005 起编号）；③ 成员本地 SQLite 开发库统一升级到 `0004_practice_review` |
| 不在范围 | 共享库迁移窗口与执行、补评 CLI 权限边界（`reviewer` 自报、`host_user` 记录、幂等与事务规则）——仍按原流程另行确认 |
| 依据 | 2026-12-14 组长发出的组成员迁移通知；仕麒确认获批 |

批准后的落地状态：

- 成员本地 SQLite 开发库：按通知执行 `python -m alembic upgrade 0004_practice_review`，并已在 2026-12-14 于仕麒本机验证并完成升级（备份 `backups/ai_assistant.db.20261214-181331.bak`）。
- 测试影响：见 3.4；当前门禁为 636 项收集、635 通过、1 跳过、0 失败。
- 如需回退，仍按第 6 节处置。
