# 错误码表

> 来源：`shared/common/exception/codes.py`。新增错误码必须同步本文件与前端。

## 1. 通用规则

- 响应体恒为 `{code, message, data, traceId}`；
- HTTP 状态码表达协议语义，`code` 表达业务语义，前端**按 code 分支**；
- `message` 面向用户，可直接展示；`data` 仅 debug 模式可能带排查信息。

## 2. 错误码

| code | HTTP | 含义 | 典型触发 | 前端建议 |
|---|---|---|---|---|
| 0 | 200 | 成功 | — | — |
| 40000 | 400 | 参数错误 / 前置条件不满足 | 缺参、时长不符、摘要为空 | 直接 toast message |
| 40100 | 401 | 未登录 / 凭证无效 | 后台未带 token | 跳登录 |
| 40300 | 403 | 无权限 | 角色越权 | 提示无权限 |
| 40400 | 404 | 资源不存在 | practiceId 不存在 | 返回列表 |
| 40410 | 404 | 内容缺失 | 视频 contentMd 为空 | 提示「联系教研补录」 |
| 40500 | 405 | 方法不允许 | 前端调用方法写错 | 检查请求 |
| 40900 | 409 | 状态冲突 | 已提交的练习再次提交 | 刷新详情 |
| 40910 | 409 | 重复提交 | 同题重复作答 | 忽略并刷新 |
| 40920 | 409 | 批改未完成 | 成绩尚未生成 | 提示稍后查看 |
| 42200 | 422 | 语义校验失败 | 字段格式正确但业务不合法 | 展示 message |
| 42900 | 429 | 每日出题限额 | 练习 >2 / 考试 >1 | 展示剩余次数 |
| 50000 | 500 | 内部错误 | 未捕获异常 | 提示稍后重试，带 traceId 反馈 |
| 50001 | 503 | LLM 不可用 | 无 key、上游超时、JSON 重试失败 | 提示稍后重试 / 转人工 |
| 50200 | 502 | 外部服务不可用 | 课程接口、VIP 上报 | 降级提示 |

## 3. 异常类对应关系

| 异常 | code | 使用方 |
|---|---|---|
| `BadRequestError` | 40000 | 全组 |
| `UnauthorizedError` / `ForbiddenError` | 40100 / 40300 | 后台 |
| `NotFoundError` | 40400 | 全组 |
| `ContentMissingError` | 40410 | 出题 / 助教 |
| `ConflictError` / `DuplicateSubmitError` | 40900 / 40910 | 练习 |
| `QuotaExceededError` | 42900 | 练习 |
| `LLMUnavailableError` | 50001 | 所有调 LLM 的领域 |
| `ExternalServiceError` | 50200 | 销售 / 外部集成 |

```python
from shared.common.exception import BadRequestError, QuotaExceededError

raise QuotaExceededError("今日练习次数已用完（2/2），明天再来吧")
```
