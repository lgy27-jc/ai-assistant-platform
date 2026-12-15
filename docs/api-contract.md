# API 契约（冻结版 v1.5.1）

> 依据：需求规格 §15.1 与 §8.3/§8.7。所有字段 camelCase；时间带时区 ISO 8601（`+08:00`）。
> 错误码见 `docs/error-codes.md`；前端联调见 `docs/integration.md`。

## 0. 统一约定

### 0.1 响应信封

```json
{ "code": 0, "message": "ok", "data": { }, "traceId": "a1b2c3d4" }
```

- `data` 永远是对象（或 null），不返回裸数组；
- 失败时 `code != 0`，`message` 可直接展示；
- 响应头带 `X-Trace-Id`，与 body 的 `traceId` 一致。

### 0.2 学员身份

按需求 §15.1 的请求示例：**studentId 放在请求体或查询参数里**，不使用自定义请求头。

- 练习发起 / 章节考试：body 里的 `studentId`；
- 视频列表 / 历史：query 里的 `studentId`；
- 提交判分：body 里的 `studentId`（v1.5 必填，校验归属）；
- 回顾详情：query 里的 `studentId`（v1.5 必填，校验归属）；
- 助教提问 / 会话：body 或 query 的 `studentId`；
- 助教四个接口的 `studentId` 缺失或空白 → 400/40000；`conversationId` 归属别人 →
  404/40400，不写入消息（详见 §2）。

> v1.5 起，提交/详情缺失或空白 `studentId` 返回 400/40000，与登录身份不一致返回
> 403/40300。客户端自报 ID 只做归属一致性校验；接入真实身份前仅用于模拟数据演示。
>
> **真实身份（v1.5.2 新增，推荐）**：调用 `POST /api/v1/auth/login`（码帮主学院账号密码）
> 得到 `token` 与 `studentId`（即码帮主用户 id），后续请求带 `Authorization: Bearer <token>`，
> 需要身份时用 `GET /api/v1/auth/me` 校验。`studentId` 由服务端从 token 反查码帮主得到
> （`getMemberInfo`），不信任客户端自报；登录失败（含码帮主业务失败/封号）统一 401/40100，
> 不使用模拟数据。过渡期 body/query 传法保留，待各上下文接入登录态后收敛。

### 0.3 分页

学员端只有「助教会话列表/消息」使用分页：`?page=1&pageSize=20`，
`data = {items,total,page,pageSize}`。练习历史按需求返回 `sessions` 数组，不分页。

### 0.4 题型与答案格式

| type | 前端渲染 | answer 格式 |
|---|---|---|
| indefinite | 多选 | `int[]`（0 基下标，升序，去重） |
| essay | 文本域 | `string` |
| code | 代码填空 | `string[]`，长度等于 blanks |
| scenario | 情境 + 文本域 | `string` |

### 0.5 固定 100 分制

- 总分固定 **100**；题型权重：选择 40% / 论述 40% / 代码 10% / 场景 10%；
- 缺题型（如无代码块跳过 code）时权重按比例重分配，总和仍 100；
- 章节考试 20/5/1/1 → 2/8/10/10；
- 出题响应的 `points` 由练习编排者用 shared 分配器赋值；
- `GradeResult.maxScore` 必须等于 `Question.points`；`totalScore = Σscore`、`fullScore = 100`。

---

## 0A. 码帮主登录（auth · 组长）

```
POST /api/v1/auth/login     { mobile, password }
GET  /api/v1/auth/me        Authorization: Bearer <token>（或 token 请求头）
```

`POST login` 成功返回 `{ token, studentId, nickname }`；失败 401/40100
（账号密码错误、上游不可达、码帮主业务失败如"暂时封号"均按失败处理）。
`studentId` 取自码帮主用户 id。`GET me` 拿 token 反问码帮主 `getMemberInfo` 校验，
成功返回 `{ studentId, nickname }`，失效/伪造返回 401/40100。
两者都**不返回**码帮主的 `mobile` / `password` 等敏感字段。

## 1. 售前咨询（sales_assistant · 家俊）

### POST /api/v1/sales/chat

请求：

```json
{
  "conversationId": "conv_1",
  "userId": "visitor_1",
  "message": "想学编程",
  "direction": "后端开发",
  "job": "Java 开发",
  "clientMessageId": "client-001",
  "selection": {"tableId": "table_1", "itemId": "job_java"}
}
```

响应 `data`：

```json
{
  "conversationId": "conv_1",
  "intent": "course_intro",
  "direction": "后端开发",
  "job": "Java 开发",
  "courses": [
    {"courseId": "c_java", "title": "Java 后端", "durationMinutes": 100, "description": "..."}
  ],
  "answer": "为你推荐以下课程……",
  "leadCaptured": true,
  "leadId": "lead_xxx",
  "table": {"tableId": "table_1", "kind": "job", "rows": []},
  "faqSources": ["报名流程"],
  "handoffAvailable": false,
  "handoffRecorded": false
}
```

- `intent`：`direction_guide / course_intro / enrollment_faq / study_faq / lead_capture`；
- `clientMessageId`：可选幂等键；同一会话/同一消息 ID 重放返回原回执，不同 payload 返回 409；
- `selection`：可选结构化选择；服务端按 `tableId` 快照校验，不能凭 `itemId` 直接执行；
- `table` / `faqSources` / `handoffAvailable` / `handoffRecorded` 为售前联调扩展字段；
- `Accept: text/event-stream` 时返回 SSE：`meta`、`delta`、`done`、`error`；`done.data` 为完整业务对象；
- 无匹配课程：`courses: []`，如实告知并引导留资，不得编造；
- 外部课程接口异常：降级到 `data/course_tree.json`，提示「课程信息稍后同步」。

---

## 2. 智能助教（teaching_assistant · 承丞）

身份约定（2026-12-14 接入，与练习/学情同一份 `shared` 依赖）：
四个端点都要 `Authorization: Bearer <token>`（或 `token` 请求头）。匿名 → `401/40100`；
body/query 里的 `studentId` **改为可选**，传了必须与 token 身份一致，不一致 → `403/40300`；
一致或不传 → 以 token 身份取数。所以 `studentId` 只用于兼容旧调用，**不能再当作访问凭据**。

### POST /api/v1/teaching/ask

```json
{ "conversationId": "conv_2", "studentId": "stu_1", "question": "什么是多态？" }
```

响应 `data`：

```json
{
  "conversationId": "conv_2",
  "answer": "多态指同一接口在不同类型上有不同实现……",
  "sources": [
    {"chapterId": "ch_py_2", "chapterTitle": "函数、异常与面向对象", "headingPath": "第3章 > 多态", "score": 0.82}
  ]
}
```

- 默认返回 JSON。指定 `Accept: text/event-stream` 时，鉴权、参数和会话归属校验通过后先发 `meta`（含 `traceId`），再用 `delta.text` 逐段发送正文。成功保存后发送 `done`，其中 `ok` 为 `true`，`data` 与 JSON 响应的 `data` 一致。流中失败发送 `error`，客户端应丢弃未收到 `done` 的预览文本。
- `sources` 固定 4 个字段：`chapterId / chapterTitle / headingPath / score`；
- 全部低于 `TEACHING_SCORE_THRESHOLD`：`sources: []`，固定「暂时无法回答，建议看视频或转人工」；
- 落库两条 `conversation_message`，assistant 的 `sources` 存上面数组；
- `conversationId` 由前端生成，但只作分组键；服务端必须按登录学员校验归属：
  已存在且属于本人 → 追加；已存在但属于别人 → 404/40400，不写消息；
  不存在 → 按新会话处理；不得把 A 的消息写入 B 的 conversationId。
- 多轮上下文：仅显式指代词或以「呢/吗/吧」结尾的 ≤8 字短追问，才把上一轮问题并入检索词；
  prompt 固定带最近 3 轮，且注明「上文只用于理解指代，不能当作知识依据」；
- 相对下限：绝对阈值之上，再丢弃低于最高命中分 84% 的切片；该比例来自当前语料/BGE-M3
  实测，换语料或 embedding 模型必须重测；
- `GET /api/v1/teaching/ui` 是非契约的内部试用页面（`include_in_schema=False`），
  由后端进程直接托管单文件 HTML；前端正式接入后可删除。

### GET /api/v1/teaching/conversations?studentId=stu_1&page=1&pageSize=20

```json
{
  "items": [
    {"conversationId": "conv_2", "lastMessage": "多态指……", "messageCount": 4, "updatedAt": "2026-12-10T12:00:00+08:00"}
  ],
  "total": 1, "page": 1, "pageSize": 20
}
```

### GET /api/v1/teaching/conversations/{conversationId}?studentId=stu_1

```json
{
  "items": [
    {"messageId": "m1", "role": "user", "message": "什么是多态？", "sources": null, "createTime": "2026-12-10T12:00:00+08:00"},
    {"messageId": "m2", "role": "assistant", "message": "多态指……", "sources": [{"chapterId": "ch_py_2", "chapterTitle": "函数、异常与面向对象", "headingPath": "第3章 > 多态", "score": 0.82}], "createTime": "2026-12-10T12:00:03+08:00"}
  ],
  "total": 2, "page": 1, "pageSize": 20
}
```

### DELETE /api/v1/teaching/conversations/{conversationId}?studentId=stu_1

响应 `data`：`{"conversationId": "conv_2", "deleted": true}`；不存在返回 40400。

---

## 3. 学情分析（learning_analytics · 仕麒）

身份约定：学情接口与练习接口共用同一套 token 校验（`Authorization: Bearer <token>`）。
匿名或无 token → `401/40100`；token 身份与路径 `studentId` 不一致 → `403/40300`；
一致 → 200。`studentId` 最终以 token 为准（码帮主 user id），客户端自报值只做一致性校验。

### GET /api/v1/analytics/student/{studentId}

```json
{
  "profile": {
    "courseCount": 2,
    "totalVideoCount": 20,
    "completedVideoCount": null,
    "overallAccuracy": 0.62,
    "subjectiveAverageScore": 0.64,
    "lastActiveAt": "2026-12-09T20:00:00+08:00"
  },
  "masteryTrend": [
    {"chapterId": "ch_py_1", "chapterTitle": "变量、类型与流程控制", "periodDate": "2026-12-07", "accuracy": 0.75}
  ],
  "weakPoints": [
    {"chapterId": "ch_py_2", "chapterTitle": "函数、异常与面向对象", "accuracy": 0.0, "reason": "建议回看「函数与异常处理」并重新练习"}
  ]
}
```

- 无数据：计数 0、比率/均分 `null`、列表 `[]`；
- `courseCount`：学生关联课程去重计数；`totalVideoCount`：课程目录视频元数据总数，
  不读取观看记录，不能据此推断完成率；
- `completedVideoCount`：v1.5 起固定返回 `null`（已看完数量不可验证），
  前端应隐藏完成率/进度条；v1.6 删除该字段；
- `overallAccuracy`：只统计 `gradingStatus == 'auto' AND score IS NOT NULL` 的作答；
  `manual`（含旧数据 manual+score）、`failed` 一律不纳入；
- `subjectiveAverageScore`：在同一有效作答范围内，只取 `essay/scenario` 且已评分项，
  按逐题得分率算术平均（0~1）；无样本为 `null`；
- `weakPoints`：与正确率共用同一有效作答范围；正确率 < `WEAK_POINT_THRESHOLD`（0.6），
  升序取前 `WEAK_POINT_MAX`（3）；章节优先取可信会话/题目来源，无法确认章节的题目只计入
  总体，不猜测章节；
- `lastActiveAt`：只取本人**已交卷**练习/章节考试的 `answeredAt` 与 `submittedAt`
  中最晚者；仅有其一取该值；两者都无、草稿、提交中、视频观看记录均为 `null`。
- 本轮不新增 `gradedCount/gradedFullScore/pendingReviewCount/sampleSize`。

---

## 4. 自主练习 / 章节考试（self_practice · 志豪）

> 路径以需求 §15.1 为准：`/practice/generate`、`/practice/grade`，不提供别名。

### 4.1 可选视频 GET /api/v1/practice/available-videos?studentId=stu_1&courseId=c_python

返回该课程下的视频元数据。甲方不提供观看进度/是否看完，v1.5 起**默认视为已看完**，
不再用 `student_video_progress` 过滤。

```json
{
  "videos": [
    {
      "videoId": "v_py_1",
      "chapterId": "ch_py_1",
      "title": "变量与数据类型",
      "durationSeconds": 1200,
      "contentMd": "# …（该视频的课件片段）",
      "summary": "Python 变量无需声明类型……",
      "contentMissing": false
    }
  ]
}
```

- `contentMissing=true` 仅表示**后端没有 `video.contentMd` 缓存**，不表示前端没有 doc；
- 前端可用 DevTools 的 doc/summary 继续出题；后端不校验观看进度/是否看完。

### 4.2 发起练习 POST /api/v1/practice/generate

```json
{
  "studentId": "stu_1",
  "courseDocument": "# 变量与数据类型
……",
  "videos": [{"videoId": "v_py_1"}, {"videoId": "v_py_2"}]
}
```

准入约定（v1.5）：

- `courseId` 可选；不传时由 `videos[].videoId` 反推唯一课程。若本地与外部目录都
  查不到这些视频（反推失败），返回 400/40000，前端应显式传 `courseId`。
- **只有已购课程可用于出题/章节考试**：课程不在该学员已购集合内返回
  403/40300，不读课件、不占配额、不调用 LLM。
- 已购来源：配置了 MBZ 凭据时走真实已购目录（`getUsersCourseList`）；
  无凭据时回退本地 `student_course` 表。免登录的公共课程目录**不是已购来源**，
  不能用于准入（演示/联调除外）。

响应 `data`：

```json
{
  "practiceId": "pr_3f9a1c2b7d4e",
  "questions": [
    {
      "id": "pr_3f9a1c2b7d4e-01",
      "type": "indefinite",
      "stem": "以下关于决策树的说法正确的是？",
      "options": [{"label": "A", "text": "…"}, {"label": "B", "text": "…"}],
      "code": null,
      "blanks": 0,
      "scenario": null,
      "points": 40.0,
      "videoId": "v_py_1"
    }
  ],
  "warnings": ["视频 v_py_2 无 contentMd 缓存，已使用 courseDocument 兜底"]
}
```

- **不返回 `referenceAnswer` / `explanation`**（防止前端提前看到答案）；
- 出题内容优先级：服务端 `video.contentMd`（若有）→ `courseDocument`；
  两者都缺失 → 404/40410（内容缺失），不调用 LLM；
- v1.5 起**单次合并出题，不要求逐视频并行**；`videoId` 仅作来源标记，可为空；
  不得按顺序轮转伪造来源；单视频内容缺失或模型失败写入 `warnings`，不阻塞整套；
- `chapterId` 落库：练习仅当所有来源属于同一章节时写入，否则为 null；章节考试使用请求中的
  `chapterId`；学情对无可靠章节的题目只计入总体，不猜测章节；
- 配额超限 → 429 / 42900，不调用 LLM；
- 时长 45–120 分钟由前端校验（需求 8.3.3），后端不重复校验。

### 4.3 提交作答 POST /api/v1/practice/grade

```json
{
  "practiceId": "pr_3f9a1c2b7d4e",
  "studentId": "stu_1",
  "answers": [
    {"questionId": "pr_3f9a1c2b7d4e-01", "answer": [0, 2]},
    {"questionId": "pr_3f9a1c2b7d4e-02", "answer": "我的作答"},
    {"questionId": "pr_3f9a1c2b7d4e-03", "answer": ["len(arr)"]}
  ]
}
```

响应 `data`：

```json
{
  "practiceId": "pr_3f9a1c2b7d4e",
  "totalScore": 85.0,
  "fullScore": 100.0,
  "correctCount": 2,
  "questionCount": 4,
  "results": [
    {
      "questionId": "pr_3f9a1c2b7d4e-01",
      "isCorrect": true,
      "score": 40.0,
      "maxScore": 40.0,
      "feedback": "正确",
      "needsManualReview": false,
      "reference": "A、C",
      "referenceAnswer": [0, 2],
      "explanation": "……"
    }
  ]
}
```

- `studentId` 必填，缺失/空白 → 400/40000；与登录身份不一致 → 403/40300；
- `answers` 字段必须提供；普通作答至少 1 条；`answers=[]` 或归一化后全部为空
  （空串/空数组/全空代码填空）均拒绝提交，返回 400/40000。
  旧字段 `confirmBlank` 即使为 true 也不能绕过校验；部分漏答仍可正常交卷；
- 重复提交 → 409 / 40910；
- `manual` 只表示自动批改未完成，落库 `score=null`、`isCorrect=false`；
  历史 `manual` 带非空分数也不计入学情，不允许新写入 `manual + 非空分数`；
- 题目快照/分值非法 → 500/50000，会话保持 `in_progress`，不写入作答、不转人工；
- 内部状态 `submitting` 用于并发提交锁，不对外暴露；lease 为
  `Settings.submit_lock_timeout_seconds`（默认 600 秒），活跃请求不自动重试，超时回收后
  旧请求写回前必须再次校验锁/状态；
- 批改失败：`needsManualReview: true`、`score: null`，不阻塞其他题；
- `reference` 是给前端直接展示的参考答案文本；`referenceAnswer` 是结构化答案（选项高亮/逐空对照）。

### 4.4 发起章节考试 POST /api/v1/practice/chapter-exam

```json
{
  "studentId": "stu_1",
  "chapterId": "ch_py_1",
  "courseId": "c_python",
  "courseTitle": "Python 基础",
  "videos": [
    {"videoId": "v_py_1", "title": "变量与数据类型", "summary": "变量与类型"},
    {"videoId": "v_py_2", "title": "运算符与流程控制", "summary": "运算符与流程"}
  ]
}
```

响应与 4.2 相同：**单章节**，摘要一次融合，不按视频拆分/并行；会话 `chapterId`
使用请求值，供学情可靠归章。

- 有合格代码块：20 选择 + 5 论述 + 1 代码 + 1 场景 = 27 题；
- 无代码块：20 + 5 + 0 + 1 = 26 题，按实际题型重新分配到 100；
- 补题后仍不足 → 503/50001，不保存残卷、不扣成功配额；
- 摘要全空 → 400/40000「该章节暂无可考内容」。

### 4.5 历史记录 GET /api/v1/practice/history?studentId=stu_1&sessionType=practice

`sessionType` 可选 `practice / chapter_exam`，缺省返回全部；只返回 `status=submitted`，按 `submittedAt` 倒序。

```json
{
  "sessions": [
    {
      "practiceId": "pr_demo_1",
      "sessionType": "practice",
      "status": "submitted",
      "courseTitle": "Python 基础",
      "startedAt": "2026-12-07T18:00:00+08:00",
      "submittedAt": "2026-12-07T18:35:00+08:00",
      "totalScore": 3.1,
      "fullScore": 4.0,
      "correctCount": 3,
      "questionCount": 4
    }
  ]
}
```

### 4.6 回顾详情 GET /api/v1/practice/{practiceId}?studentId=stu_1

```json
{
  "practiceId": "pr_demo_1",
  "studentId": "stu_1",
  "courseId": "c_python",
  "courseTitle": "Python 基础",
  "chapterId": "ch_py_1",
  "sessionType": "practice",
  "status": "submitted",
  "startedAt": "2026-12-07T18:00:00+08:00",
  "submittedAt": "2026-12-07T18:35:00+08:00",
  "totalScore": 85.0,
  "fullScore": 100.0,
  "correctCount": 3,
  "questionCount": 4,
  "items": [
    {
      "questionId": "pr_demo_1-01",
      "type": "indefinite",
      "stem": "下列哪些属于 Python 的内置类型？",
      "options": [{"label": "A", "text": "int"}],
      "code": null,
      "blanks": 0,
      "scenario": null,
      "points": 40.0,
      "videoId": "v_py_1",
      "answer": [0, 1, 3],
      "isCorrect": true,
      "score": 40.0,
      "maxScore": 40.0,
      "feedback": "正确",
      "needsManualReview": false,
      "reference": "A、B、D",
      "referenceAnswer": [0, 1, 3],
      "explanation": "int/float/bool 都是内置类型……"
    }
  ]
}
```

仅本人记录；`studentId` 必填（缺失/空白 400/40000，错人 403/40300）；
practiceId 不存在返回 40400。

- 未交卷（`in_progress` / 内部 `submitting`）不返回题目、参考答案、解析或评分，
  统一返回 400/40000「尚未交卷，暂不可回顾」；
- 内部 `submitting` 对外映射为 `in_progress`，不暴露状态名。

---

### 4.7 未交卷列表 GET /api/v1/practice/unfinished?sessionType=practice

请求携带登录令牌。可选 `studentId` 必须与令牌身份一致。`sessionType` 必填，取值为 `practice` 或 `chapter_exam`。响应的 `data.sessions` 按生成时间倒序，已交卷的记录仍通过 §4.5 查询。

```json
{
  "sessions": [
    {
      "practiceId": "pr_example",
      "sessionType": "practice",
      "courseTitle": "Python 基础",
      "startedAt": "2026-12-14T10:00:00+08:00",
      "questionCount": 4,
      "canResume": true
    }
  ]
}
```

### 4.8 继续作答 GET /api/v1/practice/{practiceId}/resume

返回原 `practiceId`、`sessionType`、`courseTitle` 和与出题响应相同的 `questions`。不创建会话，不占用出题次数，不返回参考答案、评分细则或解析。未提交的输入和题号由浏览器保存。

请求携带登录令牌。可选 `studentId` 必须与令牌身份一致。令牌身份与会话不匹配时返回 403，记录不存在时返回 404。提交锁有效期间 `canResume` 为 `false`。提交中或已交卷时请求续答返回 400。身份校验边界见 [身份与资源授权 ADR](identity-authorization-adr.md)。

---

## 5. 后台管理（admin_console · 预留）

本期不交付，`/api/v1/admin/*` 前缀已预留。若启用需先补 `admin_user` 表、JWT、分页与上传配置。

---

## 6. 错误响应示例

```json
{ "code": 42900, "message": "今日练习次数已用完（2/2），明天再来吧", "data": null, "traceId": "t-1" }
```

```json
{ "code": 40410, "message": "视频内容缺失，请联系教研补录", "data": null, "traceId": "t-2" }
```

---

## 7. 变更记录

| 版本 | 变更 |
|---|---|
| v1.0 | Day1 初版 |
| v1.1 | 去掉出题响应答案；补 maxScore/needsManualReview；统一时间 |
| v1.2 | 对齐需求：generate/grade 为正式路径（无别名）；studentId 回到 body/query；历史返回 `sessions`；补 `reference` |
| v1.3 | 尝试把分值策略归还批改领域（已废弃） |
| v1.4 | 固定 100 分制回到 shared；出题响应恢复 points；章节考试 2/8/10/10 |
| v1.5 | studentId 必填；空答需 confirmBlank；available-videos 默认已看完；generate 单次合并/内容兜底；章节考试 27/26 与 503；学情去掉可验证的完成数，仅 auto 计分 |
