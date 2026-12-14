# 测试门禁口径（组长维护，2026-12-14）

> 本文是全仓测试门禁的权威口径，避免各人引用过期数字造成误判。
> 只记录事实与归属，不替代各领域的修复实现。

## 一、当前全仓状态（实测，2026-12-14 更新）

命令：`pytest tests -q`（项目根，conda 环境）

| 指标 | 数值 |
|---|---|
| 用例总数 | 570 |
| 失败 | 12 failed |
| 错误 | 15 errors |

分布（按目录）：

| 目录 | failed | errors | 合计 | 归属 |
|---|---|---|---|---|
| `tests/learning_analytics/integration/` | 12 | 15 | 27 | 仕麒 |
| `tests/acceptance/` | 0 | 0 | 0 | 组长（已修） |
| `tests/self_practice/` | 0 | 0 | 0 | 志豪（已修） |
| **合计** | **12** | **15** | **27** | |

> 历史口径演进（避免误判）：
> - 「47 failed」：只覆盖 `tests/self_practice` 42 + `tests/acceptance` 5，已过期。
> - 「17 failed + 15 errors」：self_practice 修复后，尚含 acceptance 5，已过期。
> - 当前「12 failed + 15 errors」：组长补齐验收侧 5 项后，仅剩仕麒领域 27 项。

根因：v1.5 已购准入（`d77bed8`）合入后，这些用例的 `POST /practice/generate` 未带已购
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

全仓 `pytest tests -q` 达到 **0 failed / 0 error** 方可合并。当前缺口 27 项：
- 仕麒负责 27 项（`tests/learning_analytics/integration`：12 failed + 15 errors）
- 验收侧、self_practice 均已修复清零（组长/志豪）

## 四、复现注意

- 测试环境必须 `MBZ_PUBLIC_CATALOG_ENABLED=false` 且清空 MBZ 凭据（`tests/conftest.py`
  的 `isolated_runtime` 已统一处理），避免触网。
- 单独跑某目录时注意其 `conftest.py` 是否覆盖基座 fixture。
