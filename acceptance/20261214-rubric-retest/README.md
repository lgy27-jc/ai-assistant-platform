# 2026-12-14 评分质量复测：scenario-90 / scenario-80

被测代码 `9e6f168`。只复测两条对照，不重跑整套 14 条：用**真实 DeepSeek**、逐项评分试运行
（`ENVIRONMENT=dev` + SQLite 内存库 + `GRADING_RUBRIC_PILOT=true`），走产品真实的
「出题快照 → 交卷 → 逐项裁决」链路。产品代码与公共层均未改动。

## 方法

脚本：[run_retest.py](./run_retest.py)。

> 本次证据 JSON 的 `sha` 字段为空：脚本在记录时尚未接收 `--sha`（现已支持）。
> 被测提交以本节标题的 `9e6f168` 为准；后续复跑请加 `--sha <提交号>`。

1. 固定题目（订单日报处理流程）+ 冻结的 10 条参考要点 + 冻结作答（来自 `20261212-rubric-pilot`）；
2. 生成入口被替换为固定题目，评分表由产品在落库时按参考要点派生（`equal-binary-v1`）；
3. 每条样本走一次真实评分，并从 `practice_answer.rubric_result` 读取逐项裁决与模型信息；
4. 预期命中集合 = 10 项去掉 `omitted`；实际命中集合 = `items[].satisfied`。

## 结果（runId `367935`，请求模型 `deepseek-chat`，响应模型 `deepseek-flash`）

| 样本 | 预期 | 实际 | 逐项 | 结论 |
| --- | --- | --- | --- | --- |
| scenario-90 | 90 | **90** | **10/10** | 通过：`p8`（金额整数分）正确判为未满足 |
| scenario-80 | 80 | **90** | 9/10 | **未通过**：多判 `p9`（按门店与日期聚合） |

汇总：总分 **1/2**，逐项 **19/20**。

### 两处关键裁决

- **scenario-90 的 p8**：作答未写金额单位，模型判 `satisfied=false`、`quote=null`，
  反馈「未满足：金额以整数分计算」——整数分这一项已恢复正确。
- **scenario-80 的 p9**：作答只有「覆盖该门店与日期的旧日报结果」，模型仍判 `satisfied=true`，
  引文正是这句覆盖描述。该句只说明重跑覆盖范围，不能证明「按门店与日期分别统计」，
  与 README 记录的历史偏差一致，仍未修复。

## 结论

- 固定集门槛（14/14 总分、140/140 裁决）**仍未达成**；本轮只补齐两条对照的可复核记录。
- 逐项评分开关保持关闭；`scenario-80` 的聚合维度误判是可复现缺陷，但本轮按要求不改产品代码。
- 模型漂移已记录：请求 `deepseek-chat`、响应 `deepseek-flash`，与历史验收一致；后续比较须带模型标识。

## 限制

- 只 2 条样本、每条 1 次调用；不代表 14 条全量或模型稳定性。
- 无独立教研复核；正式启用仍需 40 条独立锁分。
- 响应模型为供应商实际返回的 `deepseek-flash`，不是请求名。

## 复现

```powershell
python acceptance/20261214-rubric-retest/run_retest.py `
    --out D:\new-assistant\_pt_a1\rubric_retest.json
```

脚本从仓库 `.env` 读取官方 DeepSeek 凭据；缺失或端点非官方 HTTPS 时直接退出。

## 证据

- [evidence/result.json](./evidence/result.json)：两条样本的预期/实际命中集合、逐项引文、模型请求/响应、traceId、调用摘要
