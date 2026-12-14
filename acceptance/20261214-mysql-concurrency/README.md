# 2026-12-14 隔离 MySQL 并发交卷与锁内失败补测（P6 / U-06）

被测代码 `9e6f168`（`codex/20261213-acceptance`）。本轮只做验收：不改产品代码、不动公共层、不推送远程。

## 环境（脚本实测，不是转述）

| 项 | 值 |
| --- | --- |
| MySQL | `@@version=8.0.27`、`@@port=3307`、`@@datadir=D:\new-assistant\_mysql_conc\data\`、`@@transaction_isolation=REPEATABLE-READ` |
| 数据库 | `conc_20261214`，`alembic upgrade head` → `0004_practice_review` |
| 应用（并发用例） | `uvicorn api.main:app` @ `127.0.0.1:8010`，`ENVIRONMENT=dev`、`LLM_PROVIDER=fake` |
| 锁内失败用例 | 进程内 `TestClient` + 同一隔离 MySQL；替换 LLM 端口注入故障，不启动第二个服务 |
| 公共层 | 未改动（`shared/`、`api/`、`composition/`、`contracts/` 均无 diff） |
| 远程 | 未推送 |

## 用例与结论

### A · 双客户端同卷并发（已签收）

脚本：[run_concurrency.py](./run_concurrency.py)，2 轮，26 题全客观卷。

| 轮次 | 结果 |
| --- | --- |
| 第 1 轮 | `200 + 409/40910`；409 文案「**正在提交**」；发起偏差 1.00 ms；只落一套成绩（`100/100`、26 行 / 26 题） |
| 第 2 轮 | `200 + 409/40910`；409 文案「**正在提交**」；发起偏差 1.01 ms；同样只落一套成绩 |

本次运行两轮 409 的文案都是「**正在提交**」（不是先后完成后的「已提交」），叠加服务端日志时间线
（[app-log.txt](./evidence/app-log.txt)），足以关闭 U-06 的「同卷并发只落一份成绩」。

### B1 · 快照预检失败后可重投（锁前，非锁内恢复）

原 B 用例用非法快照（主观题参考要点为空 / 0 分题）制造 500，但参考要点与分值的预检在 `try_claim_submission()`
**之前**执行，第一次请求**从未取得提交锁**。因此它只能证明「快照预检失败后同卷可重投」，不能证明锁内失败恢复。
记录按此口径修正，检查项与证据保留（`run.json` 中 `B-快照预检失败后可重投（锁前，非锁内恢复）`）。
该用例的 `failureReleasesLock` 在锁前路径上不具信息量，仅作回归保留，不能当作锁恢复证据。
并发用例在开发过程中迭代过多次，**入选证据只认 `run.json` 的 `1e2af2`**；更早的运行不再作为验收依据。

### B2 · 锁内失败恢复（重做，已通过）

脚本：[run_lock_failure.py](./run_lock_failure.py)（runId `3e6fe4`）。使用**合法试卷**（50 分客观 + 50 分主观，参考要点合规），
把 LLM 端口换成脚本替身：第一次批改调用在**取得提交锁之后**抛 `InternalError`，并在抛错前读库留证。

| 检查项 | 证据 |
| --- | --- |
| 批改调用时确实持有锁 | `lockSnapshotDuringGrading`：`status=submitting`、`submitStartedAt=2026-12-14T02:44:27`、`answerRows=0`、`submittedAt=null` |
| 首次请求失败且为注入故障 | `500 / 50000`，`message == "模拟判分异常（取锁后）"`，`traceId=8dc72ffe…`（脚本断言，不只靠日志） |
| 失败后回滚干净 | `in_progress`、`submitStartedAt=null`、`submittedAt=null`、`answerRows=0` |
| 同卷同作答重试成功 | `200`（`traceId=e37dd1e9…`），`submitted`，2 行作答 / 2 个不同题目、`totalScore=100.0`、`correctCount=2`、`manualRows=0`（均为脚本断言） |

这说明「取锁后失败会释放锁并可重试」有可核对证据，而不是靠预检分支推断。

### C · 崩溃后租约回收（附加观察，不计入通过判定）

预置 `submitting` + 900 秒前过期租约，新请求 200 并完成提交。脚本中该用例 `required=false`，
失败只进 `observations`，不影响总体 `passed`——与「非本次必需」的口径一致。

## SQL 复核（并发卷）

```
practice_session: status=submitted, total_score=100.00, full_score=100.00,
                  correct_count=26, question_count=26
practice_answer : 26 行 / 26 个不同题目 / 合计 100.00
重复题行          : 0
practice_review  : 0 行
```

## 限制与未覆盖

- 2 轮并发、每轮 2 个客户端，是功能补测，不是压力测试；未测高并发与长时间竞争。
- 未覆盖主观题并发（模型调用会拉长窗口，并发语义相同但未实测）。
- 锁内失败用例走进程内 TestClient（同一隔离 MySQL），不是经 uvicorn 的外部请求；注入点仅替换 LLM 端口。
- 未在**共享 MySQL** 环境执行；未推送远程。
- 隔离库是一次性实例：每轮都会留下种子会话与作答，不作为长期库使用；`--dsn` 必填以避免误写。

## 复现

```powershell
# 1) 启动隔离 MySQL 8.0.27，创建 conc_20261214 并 alembic upgrade head
# 2) 并发用例：启动应用（DATABASE_URL 指向该库，LLM_PROVIDER=fake，8010）
python acceptance/20261214-mysql-concurrency/run_concurrency.py `
    --dsn "mysql+pymysql://root@127.0.0.1:3307/conc_20261214?charset=utf8mb4" `
    --sha 9e6f168 --out D:\new-assistant\_pt_a1\concurrency.json

# 3) 锁内失败用例（无需 uvicorn）
python acceptance/20261214-mysql-concurrency/run_lock_failure.py `
    --dsn "mysql+pymysql://root@127.0.0.1:3307/conc_20261214?charset=utf8mb4" `
    --sha 9e6f168 --out D:\new-assistant\_pt_a1\lock_failure.json
```

两个脚本都自带仓库根路径引导；`--dsn` 必填且无默认值。

## 证据

- [evidence/run.json](./evidence/run.json)：并发 2 轮 + B1 + C（runId `1e2af2`；字段与数值取自脚本输出，数组为紧凑排版）
- [evidence/lock-failure.json](./evidence/lock-failure.json)：B2 锁内失败恢复（runId `3e6fe4`，脚本原样输出；含锁现场、traceId、重试结果）
- [evidence/app-log.txt](./evidence/app-log.txt)：uvicorn 时间线（A 两轮与 B1/C）；B2 为进程内 TestClient，证据以 `lock-failure.json` 为准
