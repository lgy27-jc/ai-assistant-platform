# 2026-12-13 首轮并行验收（e93fa1e）

被测代码为 `e93fa1ead9caf1dba0498d15d189fdc4d9d16eb4`（分支 `codex/20261213-acceptance`）。
本轮按验收方案执行，结论按三条线分别签收；未覆盖项逐条列在文末。

> **工作区说明**：`tests/acceptance/` 与 `acceptance/20261213-implement/` 是本轮新增、**尚未提交**的文件。
> 本机 `.git` 对当前用户不可写（`git add` 报 `index.lock: Permission denied`），提交需由有权限的会话执行：
> `git add tests/acceptance acceptance/20261213-implement && git commit`。
> 因此下文 SHA 指**被测代码**，不含本目录用例；验收轮门禁计数 451（原 438 + 新增 13），
> 后续修复批次又新增 13 条用例，当前门禁为 464。

## 一、决策落地

| 决策 | 落地方式 | 证据 |
| --- | --- | --- |
| Q1 读侧鉴权只记录缺口 | 新增断言用例，固定「历史/学情按 studentId 直读返回 200」的现状，不改产品代码 | [known-gaps.json](./evidence/known-gaps.json) · `test_read_side_has_no_ownership_check` |
| Q2 只修一个 P0 | 验收轮**未动用修复额度**（产品代码 0 处改动）；后续修复批次按决策改了 4 个产品文件，见第七节 | `git status --short` |
| Q3 可控模型 | 学情 50% 断言全部由脚本模型产出（100 / 0 / 抛错待评），未调用真实 DeepSeek | [p0-cases.json](./evidence/p0-cases.json) |
| Q4 隔离副本补演练 | 独立 MySQL 8.0.27（datadir `_mysql_drill`，端口 3307）完成新装、旧库升级、降级、再升级 | [mysql-drill.json](./evidence/mysql-drill.json) |
| Q5 分线签收 | 三条线分别给结论，见第二节；不合并成一句「集成通过」 | 本文 |
| Q6 强制未覆盖清单 | 每条含编号、原因、责任人、下次批次；未覆盖项不计入通过数 | 第四节 |

用例实现上复用团队基座：应用、数据库与客户端来自 `tests/conftest.py` 的
`app` / `client` / `db_session` / `fake_llm`，本包只把 `fake_llm` 的应答脚本化。

## 二、三条签收线

### 1. 本地学生端 —— **未验完**

接口层 P0 全绿（13 条用例：出题与分值、交卷与权限、评分与学情、配额与跨日、跨源预检）。
**缺口是 P0-05 浏览器端到端**：本机无 Playwright/Puppeteer，无法驱动 Edge 桌面与窄屏，SPA 的交互、
窄屏布局与视觉态未执行。按方案口径记「未验完」，不以接口断言替代页面结论。

已覆盖的页面相关证据：静态资源全部 200、服务端 `app.js` 含 `center/practice`、`center/chapter`、
`center/analytics` 路由、前端单元测试 9/9。

### 2. 团队集成 —— **未验完**

门禁全绿：pytest 451 项（450 通过 / 0 失败 / 1 跳过）、前端 9 项、Ruff、架构约束退出码 0。
**缺口是各模块浏览器业务链**（售前、助教、目录、登录切换）：无浏览器环境，只保留了模块级 pytest 结果，
不把自动化回归当作浏览器主链通过。

### 3. 逐项评分可启用 —— **阻断**

固定 14 条历史实测为 **12/14**（`scenario-90`=100、`scenario-80`=90），本轮未复跑（P1-03）；
独立教研评审人与 40 条锁分样本仍未指定。两个条件都不满足，开关保持关闭。

## 三、P0 / P1 用例结果

| 编号 | 内容 | 结果 |
| --- | --- | --- |
| P0-00 | 5173 跨源预检（in-process 断言 + 运行中后端实测）+ SPA 静态冒烟 | 部分（后端进程 SHA 不可确认） |
| P0-01 | 门禁：pytest / 前端 / Ruff / 架构 | 通过（451 / 9 / 通过 / 0） |
| P0-02 | 请求正文优先；章节卷 27 与 26 题、均 100.00 分；交卷前无答案 | 通过 |
| P0-03a | 空答 400、错人 403、跨卷 400、非法快照 500 无残卷、重复交卷 409 | 通过 |
| P0-03b | 读侧无归属校验（已知缺口） | 通过（记录现状） |
| P0-04 | 100 / 0 / 待评三卷落库一致，学情正确率与主观均分均 50% | 通过 |
| P0-05 | 浏览器端到端（Edge 桌面 + 窄屏） | **未覆盖** |
| P0-06 | 隔离 MySQL：新装、旧库升级 0003、降级、再升级 | 通过 |
| P1-01 | 配额第 3 次 429、前一日会话不占当日配额、时长 4 个边界 | 部分（时长边界见未覆盖） |
| P1-02 | 售前 / 助教 / 目录 / 登录的浏览器主链与故障 | **未覆盖** |
| P1-03 | 真实 MBZ 公开目录抽样；真实 DeepSeek 14 条复测 | 部分（MBZ 通过，DeepSeek 未复跑） |

真实依赖抽样：`python -m scripts.check_mbz` → public 模式 32 门课程 / 774 个视频（8 条含摘要与正文）。

## 四、未覆盖清单

| 编号 | 未覆盖项 | 原因 | 责任人 | 下次批次 |
| --- | --- | --- | --- | --- |
| U-01 | P0-05 SPA 浏览器主链（练习 / 章节 / 学情、窄屏、错误态） | 无浏览器自动化环境 | 前端 + 志豪 | 下一批次，需装 Playwright 或人工执行 |
| U-02 | P1-02 各模块浏览器主链与故障（售前、助教、目录、登录切换） | 同上 | 家俊、承丞、目录与前端 | 下一批次 |
| U-03 | 前端时长边界 2699/2700/7200/7201 | 校验在 `practice.js`，需浏览器或 JS 单测承载；后端不重复校验 | 前端 | 下一批次补 JS 单测 |
| U-04 | 真实 DeepSeek 固定 14 条复测 | **部分（2026-12-14）**：两条对照已复测——`scenario-90` 90/90、10/10 项通过；`scenario-80` 仍多判 `p9`（90 vs 80、9/10）。14 条全量与独立教研评审仍未做 | 仕麒 | 见 [20261214-rubric-retest](../20261214-rubric-retest/README.md)；全量复测待下一批 |
| U-05 | 真实 MBZ 已购路径 | 无测试账号与凭据 | 目录负责人 | 账号就绪后 |
| U-06 | ~~同卷并发双提交（MySQL 双客户端）~~ **已覆盖（2026-12-14）** | **并发**：隔离 MySQL 8.0.27 双客户端同卷 2 轮，均 200 + 409/40910、只落一份 26 题成绩。**锁内失败恢复**：合法试卷在取锁后注入异常（进程内 TestClient + 隔离 MySQL，仅替换 LLM 端口）→ 现场 `submitting` + 锁时间非空 → 500 后回 `in_progress`、锁释放、无残卷 → 同卷重试成功（另：预检失败重投、租约回收分别记为锁前用例与附加观察） | 仕麒 | 已完成，见 [20261214-mysql-concurrency](../20261214-mysql-concurrency/README.md) |

## 五、复现方式

```powershell
# 门禁
$env:PYTHONUTF8=1; $env:PYTHONPATH='D:\new-assistant'
python -m pytest tests contexts/sales_assistant/tests -q -p no:cacheprovider -p pt_fs_mode
node frontend/api.test.mjs
python -m ruff check --no-cache .
python -m importlinter.cli lint

# 验收用例（13 条）
python -m pytest tests/acceptance -q -p no:cacheprovider -p pt_fs_mode

# 隔离 MySQL 演练（端口 3307，独立 datadir）
$env:DATABASE_URL='mysql+pymysql://root@127.0.0.1:3307/acc_old?charset=utf8mb4'
python -m alembic upgrade 0002   # → head → downgrade 0002 → head
```

## 六、证据索引

- [gates.json](./evidence/gates.json)：四条门禁的命令、计数与复现注意事项
- [p0-cases.json](./evidence/p0-cases.json)：13 条用例与编号映射
- [mysql-drill.json](./evidence/mysql-drill.json)：迁移与回滚四步
- [spa-smoke.json](./evidence/spa-smoke.json)：静态资源、路由、文件哈希、前端单测
- [known-gaps.json](./evidence/known-gaps.json)：读侧鉴权缺口、待评卷显示 0 分、浏览器未覆盖

## 七、修复批次（2026-12-13 决策落地）

### A · 逐项语义对照（P1）— **未达标，按 Q2 止损延期**

- [expected-sets.json](./expected-sets.json)：14 条样本的预期命中集合，逐条核对作答文本后冻结；
  两条全错样本显式记为空集合。
- [rubric-items-report.json](./evidence/rubric-items-report.json)：最新一次真实实跑（14:44）的逐项对照。
- 结果：**总分 12/14，逐项裁决 138/140**。两处失败都是「多判一项」：
  `scenario-90` 多判 `p8`（金额整数分），`scenario-80` 多判 `p9`（按门店与日期聚合）。
- 结论：不调提示词、不改评分表；因止损未重跑真实模型，直接采用 14:44 那次实跑结果做逐项对照。
  14/14 门槛保持未达成，逐项评分开关继续关闭。后续修复方向由 40 条独立评审集裁决。
- **限制**：预期集合由自动化代理按作答文本推导（非独立教研签字），只证明「模型裁决与作答事实不一致」，
  不能替代教研对参考答案正确性的判断。

### B · 待评展示（P3）— 完成

- 新增 `frontend/result-summary.js` 纯函数：全卷待评显示「待评」，部分待评显示「已判 x/y 分（整卷 100）」，
  无待评保持原口径；结果页与回顾页共用，并显示「本卷 N 题待评」。
- 5 条 node 用例，见 [p3-p5-display.json](./evidence/p3-p5-display.json)。

### C · 补评命令（P4，单独交付）— 完成

- `practice_review` 表 + 迁移 `0004_practice_review`；`scripts/regrade.py` 受控 CLI。
- 补评、会话汇总、审计同事务；`operation_id` 幂等（复用到其他题目会被拒绝）；10 条用例；
  SQLite 上完成 `upgrade → downgrade → upgrade` 演练，见 [p4-regrade.json](./evidence/p4-regrade.json)。

### D · 学情口径文案（P5）— 完成

- 学情页固定说明「待评题目暂不计入学情统计」，只改文案，未新增接口字段。

### E · 身份与授权 ADR（P2）— 草案待评审

- [identity-authorization-adr.md](../../docs/identity-authorization-adr.md)：定义签发方、凭据形态、
  401/403 语义、越权测试清单与迁移顺序；一期明确不引入「自己发给自己」的 token。

### 本轮修复后的门禁

pytest 468（467 通过 / 0 失败 / 1 跳过）、前端 16（api 9 + result-summary 7）、Ruff 通过、架构约束退出码 0。
注意：468 是「e93fa1e 已提交部分 + 未提交修复批次」的结果，提交后需在新的 SHA 上重跑。
