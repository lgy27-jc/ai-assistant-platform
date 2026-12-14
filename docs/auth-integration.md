# 码帮主登录接入方案（给各上下文负责人）

> 组长已完成服务端登录能力（`shared/infrastructure/auth`、`api/routes/auth`），
> 本文说明各上下文如何接入。组长不修改组员代码，以下改动由各领域负责人自行完成。

## 一、组长已提供的能力（无需重复实现）

| 接口 / 工具 | 位置 | 行为 |
|---|---|---|
| `POST /api/v1/auth/login` | `api/routes/auth.py` | 码帮主账号密码登录；成功返回 `{token, studentId, nickname}`，失败 401/40100 |
| `GET /api/v1/auth/me` | `api/routes/auth.py` | `Authorization: Bearer <token>` 校验；成功返回 `{studentId, nickname}`，失效/伪造 401/40100 |
| `verify_token(token)` | `shared/infrastructure/auth/mbz_identity.py` | 服务端拿 token 反问码帮主 `getMemberInfo`，返回 `MbzIdentity(studentId, nickname)`；失败抛 `UnauthorizedError` |

关键设计：

- **不解析 JWT payload 当身份**：payload 不验签、可伪造；每次反问码帮主才是可信的。
- **不返回敏感字段**：码帮主 `userInfo` 含 `mobile`、MD5 `password`，一律不下发。
- **登录成功即成功、失败即失败**：上游 `success=false`（含封号 code=20002）、非 20000、
  网络失败，全部 401，不降级、不用模拟数据。

## 二、各上下文需要做的（组长不代改）

### 1. 前端（整页统一）

- 增加一个登录入口，调用 `POST /api/v1/auth/login`，保存返回的 `token`（localStorage/sessionStorage）。
- 之后所有需要身份的请求带 `Authorization: Bearer <token>`。
- 401/40100 时清除 token 并跳登录。

### 2. 自主练习 / 章节考试（志豪）

当前 `studentId` 由客户端自报（`self_practice/interface/routes.py` 的 Query/Body）。
需要：

- 新增依赖：从请求头 token 调 `verify_token()` 得到 `studentId`（组长可提供依赖函数，需你提 issue 确认签名）。
- 已购准入用**解析出的 studentId**，忽略客户端自报值；或校验两者一致，不一致 403。
- 出题/考试的 `student_course` 已购查询用该 studentId（码帮主用户 id）。

### 3. 智能助教 / 售前 / 学情（承丞、家俊、仕麒）

身份依赖已统一在 `shared/infrastructure/auth/dependencies.py`（`get_identity` /
`resolve_student_id`），各领域**直接 re-export 同一函数对象**，不要复制或包装：

```python
from shared.infrastructure.auth.dependencies import get_identity, resolve_student_id
```

- **学情（仕麒）**：`GET /analytics/student/{studentId}` **已接入**（2026-12-14，`contexts/learning_analytics/interface/routes.py`）——路径 id 与 token 身份一致 200，冒用 403/40300，匿名 401/40100；
- **助教（承丞）**：会话列表/消息/删除/提问 4 个接口复用同一依赖，按解析出的 studentId 校验归属；
- **售前（家俊）**：游客咨询场景，暂不接身份；
- 不要再让任何接口把客户端自报的 `studentId` 当真实身份。

`tests/shared/test_auth_dependencies.py` 锁定 re-export 一致性——若有人包装 wrapper，
`dependency_overrides[get_identity]` 会静默失效，该测试会失败。

## 三、为什么不用"只解析 token payload"

测试时看到 token 是 JWT，payload 有 `id`，但它**没有本地验签密钥**。
客户端可自行拼一个含任意 `id` 的 JWT；只解析 payload 等于没有鉴权。
`getMemberInfo` 接口用 token 反问码帮主，由码帮主判定有效性，才是"登录成功即成功"的语义。

## 四、验证方式

```bash
python -m pytest -q tests/api/test_auth.py
```

联调（需有效 token）：

```bash
curl -H "Authorization: Bearer <token>" http://127.0.0.1:8000/api/v1/auth/me
```

返回 `{"code":0,"data":{"studentId":"...","nickname":"..."}}` 表示成功；
伪造/失效 token 返回 401/40100。
