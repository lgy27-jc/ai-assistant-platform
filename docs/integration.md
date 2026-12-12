# 前后端联调指南（组员 + 前端共用）

## 1. 统一信封

所有接口返回：

```json
{ "code": 0, "message": "ok", "data": { }, "traceId": "a1b2c3" }
```

- `code === 0` 才是成功；HTTP 500 也可能带业务 code；
- 失败时 `data` 一般为 null（debug 模式可能带 details）；
- 报错时把 `traceId` 一起展示/记录，后端日志可精确检索。

## 2. 学员身份

按需求 §15.1：**studentId 放在请求体或查询参数里**（不使用自定义请求头）。

- 练习发起 / 章节考试：body `{"studentId": "stu_1", ...}`；
- 视频列表 / 历史：query `?studentId=stu_1`；
- 提交 / 回顾：v1.5 起 `studentId` 必填（grade body、详情 query）；缺失/空白 400/40000，错人 403/40300；
- 助教提问 / 会话：body 或 query 的 `studentId`；
- 售前（sales）为游客场景，不需要 studentId；
- 缺失时后端返回 40000，前端在 api 层统一从登录态补上。

## 3. 时间

- 所有时间字段为**带时区** ISO 8601，例如 `2026-12-10T12:00:00+08:00`；
- 纯日期字段（如 `periodDate`）为 `YYYY-MM-DD`；
- 前端直接用 `new Date(value)` 即可，不要手工 +8 小时。

## 4. 分页

请求：`?page=1&pageSize=20`（page 从 1 开始，pageSize 最大 100）。

响应 `data`：

```json
{ "items": [], "total": 0, "page": 1, "pageSize": 20 }
```

列表页统一用这一套，不要一项一个结构。
练习历史按需求返回 `data.sessions`（数组），不分页；其余列表用 `items`。

## 5. 空值约定

| 类型 | 无数据时 |
|---|---|
| 计数（课程数、题数） | `0` |
| 比率 / 平均分 / 分数 | `null` |
| 列表（趋势、薄弱点、题目） | `[]` |
| 文本（反馈、解析） | `""` |

## 6. 错误处理建议

```ts
if (res.data.code !== 0) {
  ElMessage.error(res.data.message)
  console.warn('traceId', res.data.traceId)
  return Promise.reject(res.data)
}
return res.data.data
```

- 42900：提示配额，不要自动重试；
- 50001：提示「智能服务稍后重试」，可提供「转人工」入口；
- 40410：提示教研补录，不展示空题。

## 7. SSE（可选，v1.0 非必须）

聊天页先用普通 JSON 接口即可。若启用流式，统一协议：

```
event: meta
data: {"traceId":"..."}

event: delta
data: {"text":"增量"}

event: done
data: {"ok":true}

event: error
data: {"code":50001,"message":"..."}
```

后端用 `shared.infrastructure.web.sse.sse_response` 生成，前端只写一次 EventSource/fetch 解析。

## 8. 前端联调顺序（Mock 先行）

1. 按 `docs/api-contract.md` 的 JSON 示例写 mock；
2. 页面先跑通交互（loading / empty / error / 成功）；
3. 后端接口交付后，把 mock 换成真实请求（只改 api 层）；
4. 联调时先看 `traceId`，再看后端日志 `http request`（method/path/status/durationMs）。

## 9. CORS 与 trace

- 开发默认允许所有来源（`CORS_ORIGINS=*`），生产请改成前端域名；
- 响应头 `X-Trace-Id` 已暴露，前端可读取并在报错弹窗中展示。

## 10. 路由顺序（后端自查）

同一前缀下，**静态路径必须写在动态路径之前**：

```
GET /api/v1/practice/history            # 先
GET /api/v1/practice/available-videos   # 先
GET /api/v1/practice/{practiceId}       # 后
POST /api/v1/practice/generate          # 与 GET {practiceId} 不同方法，不冲突
POST /api/v1/practice/grade              # studentId 必填；至少作答一题，confirmBlank 不再生效
```

否则 `history` 会被当成 `practiceId`。