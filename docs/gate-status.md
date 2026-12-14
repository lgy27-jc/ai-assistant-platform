# 测试门禁口径（组长维护，2026-12-14）

> 本文是全仓测试门禁的权威口径，避免各人引用过期数字造成误判。
> 只记录事实与归属，不替代各领域的修复实现。

## 一、当前全仓状态（实测，2026-12-14 更新）

命令：`pytest -q`（项目根，conda 环境）

| 指标 | 数值 |
|---|---|
| 用例总数 | 636 |
| 失败 / 错误 | **0 failed / 0 error**（1 skipped） |

各领域均已修复：`tests/learning_analytics/integration`（仕麒）、`tests/acceptance`（组长）、
`tests/self_practice`（志豪）全部通过；新增 `tests/shared/test_auth_dependencies.py`
锁定身份依赖 re-export 一致性。

> 历史口径演进（避免误判）：
> - 「47 failed」：self_practice 42 + acceptance 5，已过期。
> - 「17 failed + 15 errors」：self_practice 修复后，已过期。
> - 「12 failed + 15 errors」：acceptance 修复后，已过期。
> - 当前：0 failed / 0 error（各领域修复与仕麒 28 项回归合入后）。
>
> 已知偶发：`contexts/sales_assistant/tests/test_sync_catalog.py::test_failed_lookup_filters_demos_and_previous_sync_batches`
> 全量跑时偶发失败、单独跑通过（时间/状态依赖），非本次改动引入，待家俊领域排查。

根因（历史）：v1.5 已购准入（`d77bed8`）合入后，旧用例的 `POST /practice/generate` 未带已购
凭据，返回 `40300 该课程未购买，无法出题`，而断言期望 200。属测试数据/调用方式未跟上
新契约，不是准入逻辑本身的问题。

## 二、测试边界归属（按 README §10）

| 测试目录 | 归属 | 说明 |
|---|---|---|
| `tests/self_practice/**` | 志豪 | 已补齐夹具，当前全绿 |
| `tests/learning_analytics/integration/**` | 仕麒 | 明确划归仕麒；其领域 `learning_analytics` 的集成用例 |
| `tests/acceptance/**` | 组长（测试基座）+ 领域负责人 | P0 验收用例跨领域；基座 fixture 由组长维护，业务造数由对应用例负责人补 |
| `tests/api/**`、`tests/conftest.py` | 组长 | 登录接口与全组公共基座 |

结论：

- `tests/learning_analytics/integration` 明确划归**仕麒**，由其补已购造数（`seed_purchase`
  fixture 已在 `tests/conftest.py` 提供）并修正调用方式。
- `tests/acceptance` 的 P1 新增用例：用例本身属验收（跨领域），**由组长在基座层提供
  公共已购 fixture，具体 P1 用例由对应领域负责人（志豪/仕麒）补**；组长不代改业务用例。
- 组长侧已完成：`tests/conftest.py` 的 `seed_purchase` fixture、`scripts/sync_purchased_courses.py`
  生产造数、`composition/` 授权声明、`api/auth` 登录能力。

## 三、门禁达标条件

全仓 `pytest -q` 达到 **0 failed / 0 error** 方可合并。**当前已达标**（636 项，0 failed / 0 error / 1 skipped）。

后续改动需保持：新增身份依赖时跑 `tests/shared/test_auth_dependencies.py` 确认 re-export
仍是同一函数对象；学情/助教接入鉴权后复跑本目录与 acceptance。
- 验收侧、self_practice 均已修复清零（组长/志豪）

## 四、复现注意

- 测试环境必须 `MBZ_PUBLIC_CATALOG_ENABLED=false` 且清空 MBZ 凭据（`tests/conftest.py`
  的 `isolated_runtime` 已统一处理），避免触网。
- 单独跑某目录时注意其 `conftest.py` 是否覆盖基座 fixture。
