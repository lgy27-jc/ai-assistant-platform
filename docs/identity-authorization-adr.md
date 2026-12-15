# 身份与资源授权 ADR

- 状态：已批准并落地（2026-12-14）
- 日期：2026-12-13（初稿）
- 背景：2026-12-13 首轮验收确认 `GET /api/v1/practice/history` 与
  `GET /api/v1/analytics/student/{studentId}` 按路径/查询参数直接取数，**不校验调用者归属**；
  `POST /api/v1/practice/grade` 仅校验会话所属学生与请求 `studentId` 一致，属于「自报身份」而非认证。
  在接入真实学生数据或公网开放前必须解决。

## 1. 问题定义

| 接口 | 现状 | 风险 |
| --- | --- | --- |
| `GET /practice/history?studentId=` | 任意 studentId 可读 | 越权读取他人练习与成绩 |
| `GET /practice/{practiceId}?studentId=` | 同上 | 越权读取他人作答与参考答案 |
| `GET /analytics/student/{studentId}` | 同上 | 越权读取他人学情 |
| `POST /practice/grade` | 校验 `session.studentId == 请求 studentId` | 只能证明「两个字段一致」，不能证明是谁在调用 |

## 2. 需要先定的三件事（本 ADR 不给结论）

1. **签发方**：由谁签发学生身份？候选：码帮主学院账号体系、学校统一身份、平台自建账号。
2. **凭据形态**：短期 token（JWT/HMAC）还是服务端会话 Cookie；有效期与刷新方式。
3. **角色与范围**：学生本人、获授权教师、运营；教师可见范围是否需要二次授权。

## 3. 一期建议（在签发方确定前不落地）

- 不引入「自己发给自己」的 token：没有可信签发方时，任何自签凭据都不构成认证。
- 落地顺序：**先接入真实身份 → 再在接口层加统一依赖 `current_principal` → 最后逐个资源补归属校验**。
- 资源校验统一规则：
  - 未提供凭据 → `401 / 40100`；
  - 有凭据但非本人且无授权 → `403 / 40300`；
  - `studentId` 从凭据推导，**不再从路径或查询参数取**（保留参数仅用于教师视角，需授权）。

## 4. 验收要求

| 用例 | 期望 |
| --- | --- |
| 学生 A 用 A 的凭据读 A 的 history/detail/analytics | 200 |
| 学生 A 用 A 的凭据读 B 的 history/detail/analytics | 403 |
| 无凭据访问上述接口 | 401 |
| 教师凭据读授权范围内学生 | 200；越界 403 |
| 凭据过期/篡改 | 401 |

## 5. 迁移与兼容

- 双读期：接口同时接受新旧调用方式，旧方式只允许在隔离演示环境使用，并在日志里标记 `legacy-identity`。
- 切换前必须补齐：前端登录态、token 存储与刷新、退出登录失效、越权回归用例。
- 本 ADR 通过前，`docs/grading-rubric-pilot.md` 的「隔离演示」限制继续有效：只允许合成数据。

## 6. 关联

- 验收缺口：`acceptance/20261213-implement/evidence/known-gaps.json` GAP-01
- 补评审计：`practice_review` 的 `reviewer` 为**自报标识**，`host_user` 为执行环境记录，
  一期身份保证范围以本 ADR 为准；受控运维环境是唯一权限边界。

## 7. 实施进展（2026-12-14）

签发方确定为**码帮主学院账号体系**：`/auth/login` 用账号密码换 token，
`get_identity` 每次请求拿 token 反问码帮主 `getMemberInfo` 得到可信 studentId
（不解析 JWT payload，避免伪造）。身份依赖统一放在
`shared/infrastructure/auth/dependencies.py`，各领域 re-export 同一函数对象。

| 接口 | 状态 |
| --- | --- |
| `POST /auth/login`、`GET /auth/me` | 已上线 |
| 练习/考试 7 个接口 | 已接入 token 校验（401/403/200） |
| `GET /analytics/student/{studentId}` | 已接入 token 校验（401/403/200） |
| 助教会话 4 个接口 | 已接入 token 校验（401/403/200，复用同一 shared 依赖） |

历史 GAP-01 证据不改写；学情/助教接入后的 401/403/200 三态结果另建当日验收记录
（`acceptance/20261215-auth-landing/evidence/analytics-teaching-auth.json`）。
缓存策略：本次不做 token 缓存（先保证语义），TTL/撤销/降级另行评估。
