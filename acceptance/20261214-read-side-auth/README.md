# 2026-12-14 读侧鉴权验收记录（学情接入）

> **范围**：只覆盖 P0-03b「读侧必须登录、不能读他人数据」中学情接口那一半，不是完整验收轮。
> 学情模块由仕麒负责；练习历史（志豪）与助教（承丞）不在本记录内。
> 历史证据 `acceptance/20261213-implement/evidence/known-gaps.json` **不改写**，按审批意见另建本记录。

被测基线：`69b5b17`（组长身份依赖统一到 `shared/infrastructure/auth/dependencies.py`）
加本批次改动（`contexts/learning_analytics/interface/routes.py` 与对应测试，同一次提交）。

## 一、改动

| 文件 | 改动 |
| --- | --- |
| `contexts/learning_analytics/interface/routes.py` | 加 `Depends(get_identity)` + `resolve_student_id`，`studentId` 以 token 为准 |
| `tests/learning_analytics/support.py`（新增） | `install_claimed_student_identity` 从 `test_grading_flow.py` 提出，并同时替换学情路由的身份解析 |
| `tests/learning_analytics/**` | 4 个模块改为引用同一替身；每个模块只保留 1 个 autouse 身份夹具（不叠加） |
| `tests/learning_analytics/interface/test_student_analytics_auth.py`（新增） | 401/403/200 三态回归 + 共享函数对象断言 + 两种凭证请求头 |
| `tests/acceptance/test_p0_student_flow.py` | P0-03b 里「学情暂不作鉴权断言」改为 401/403/200 断言（缺口已关闭） |

## 二、三态结果

| 场景 | 期望 | 实测 | 用例 |
| --- | --- | --- | --- |
| 匿名（无任何凭证） | 401 / 40100 | 通过 | `test_anonymous_is_401_without_login` |
| 带 token 但上游判定失效 | 401 / 40100 | 通过 | `test_rejected_token_is_401` |
| 本人读自己 | 200 | 通过 | `test_matching_student_is_200_and_scoped_to_token` |
| 冒用他人 `studentId` | 403 / 40300 | 通过 | `test_other_student_is_403` |
| 验收口径（P0-03b 全链） | 历史 401、本人 200、冒用 403 | 通过 | `test_read_side_requires_login_and_blocks_cross_student` |
| 两种凭证头 `token` / `Authorization: Bearer` | 都能解析出同一身份 | 通过 | `test_both_credential_headers_are_accepted` |
| 路由引用的是 shared 同一函数对象 | `is` 断言成立 | 通过 | `test_route_uses_shared_identity_objects` |

统计范围断言：本人 200 的响应里不含他人的 `lastActiveAt`（同存量库里 `stu_2` 有已交卷会话时仍为 `null`），
证明取数以 token 身份为准，而不是路径参数。

### 真实联调（本机 8000，新代码进程，真实码帮主 token）

用 2026-12-14 登录得到的真实 token（studentId `2130590666457264130`）只读打接口，未改任何数据：

| 请求 | 实测 |
| --- | --- |
| 匿名 `GET /analytics/student/stu_1` | 401 `{"code":40100,"message":"缺少登录凭证"}` |
| `Authorization: Bearer <真实token>` + 本人 id | 200，空画像（`courseCount=0`、比率 `null`） |
| 同一 token + `studentId=stu_1` | 403 `{"code":40300,"message":"身份与登录凭证不一致"}` |

每个请求反问码帮主 `getMemberInfo` 实测 **0.248 / 0.256 / 0.252 秒**（三次），即每请求固定多约 0.25 秒；
本次按审批第 6 条不做 token 缓存。验证完已停掉该进程（8000 现已空）。

## 三、门禁（本批次实测）

| 门禁 | 结果 |
| --- | --- |
| `pytest -q`（全仓） | 646 项 / **0 failed / 0 error** / 1 skipped（junit 计数） |
| `pytest tests/learning_analytics` | 65 passed |
| `node --test frontend/*.test.mjs` | 20 passed |
| `lint-imports` | 7 contracts kept, 0 broken |
| `ruff check .` | **全仓 6 处未过**，均在本批次范围外（见第四节）；`contexts/learning_analytics`、`tests/learning_analytics`、`tests/acceptance/test_p0_student_flow.py` 全部通过 |

注：默认 `pytest` 跑完后，本机环境会拦截 `%TEMP%\pytest-of-Windows\garbage-*` 的批量删除
（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`，131 个文件 > 阈值），使退出码变 1；加
`--basetemp=<独立目录>` 后退出码 0。用例结果以 junit 计数为准（0 failed / 0 error / 1 skipped）。

## 四、未覆盖 / 遗留

| 编号 | 事项 | 归属 |
| --- | --- | --- |
| G-01 | `ruff check .` 6 处：`contexts/self_practice/interface/dependencies.py`（I001 + 3×F401 未用 import）、`shared/infrastructure/auth/mbz_sync.py`（UP035）、`tests/shared/test_auth_dependencies.py`（I001） | 组长 / 志豪（本批次未改他人文件） |
| G-02 | 助教会话 4 个端点仍未接入身份，跨学员可读可删 | 承丞 |
| G-03 | 真实联调只覆盖学情读接口；练习/助教侧与浏览器页面未重跑（本次未改前端） | 后续批次 |
| G-04 | 本次不做 token 缓存（审批第 6 条），每请求仍反问一次码帮主 | 后续评估 |
