# API 契约（Day 1 冻结版）

所有接口返回统一信封：`{"code": 0, "message": "ok", "data": {...}, "traceId": "..."}`。
错误码见 `shared/common/exception/codes.py`；字段名一律 camelCase，与 `contexts/self_practice/domain/ports.py` 的 Pydantic 模型一致。时间使用 ISO 8601。题型取值：`indefinite` / `essay` / `code` / `scenario`。

### 1. 发起自主练习 POST /api/v1/practice/start

**Request:**

```json
{
  "studentId": "stu_1",
  "courseDocument": "# 机器学习\n...",
  "videos": [{"videoId": "v1"}]
}
```

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "practiceId": "pr_1",
    "questions": [
      {
        "id": "q1",
        "type": "indefinite",
        "stem": "以下关于决策树的说法正确的是？",
        "options": [{"label": "A", "text": "..."}, {"label": "B", "text": "..."}],
        "code": null,
        "blanks": 0,
        "scenario": null,
        "referenceAnswer": [0],
        "explanation": "...",
        "videoId": "v1"
      },
      {
        "id": "q2",
        "type": "code",
        "stem": "补全以下代码",
        "options": [],
        "code": "x = ___(1)___",
        "blanks": 1,
        "scenario": null,
        "referenceAnswer": ["len(arr)"],
        "explanation": "...",
        "videoId": "v1"
      }
    ]
  },
  "traceId": "t-123"
}
```

### 2. 提交练习作答 POST /api/v1/practice/submit

**Request:**

```json
{
  "practiceId": "pr_1",
  "answers": [
    {"questionId": "q1", "answer": [0, 2]},
    {"questionId": "q2", "answer": ["我的作答"]}
  ]
}
```

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "practiceId": "pr_1",
    "totalScore": 8.5,
    "fullScore": 10,
    "results": [
      {
        "questionId": "q1",
        "isCorrect": true,
        "score": 1.0,
        "feedback": "正确",
        "reference": "解析..."
      }
    ]
  },
  "traceId": "t-123"
}
```

### 3. 发起章节考试 POST /api/v1/practice/chapter-exam

**Request:**

```json
{
  "studentId": "stu_1",
  "chapterId": "course_1",
  "courseId": "course_1",
  "courseTitle": "机器学习",
  "videos": [
    {"videoId": "v1", "title": "决策树", "summary": "要点A"},
    {"videoId": "v2", "title": "随机森林", "summary": "要点B"}
  ]
}
```

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "practiceId": "pr_2",
    "questions": [
      {
        "id": "q1",
        "type": "indefinite",
        "stem": "...",
        "options": [{"label": "A", "text": "..."}],
        "code": null,
        "blanks": 0,
        "scenario": null,
        "referenceAnswer": [0],
        "explanation": "...",
        "videoId": "v1"
      }
    ]
  },
  "traceId": "t-123"
}
```

> 题量固定 20 道 `indefinite` + 5 道 `essay` + 1 道 `code` + 1 道 `scenario`（无代码块时静默跳过 `code`）。

### 4. 练习/考试记录列表 GET /api/v1/practice/history?studentId=stu_1&sessionType=practice

**Request:** 无 body，`sessionType` 取 `practice` / `chapter_exam`，缺省返回全部。

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "sessions": [
      {
        "practiceId": "pr_1",
        "startedAt": "2026-12-10T04:00:00",
        "status": "submitted",
        "sessionType": "practice",
        "courseTitle": "机器学习",
        "correctCount": 8,
        "questionCount": 10
      }
    ]
  },
  "traceId": "t-123"
}
```

### 5. 练习/考试回顾 GET /api/v1/practice/{practiceId}

**Request:** 无 body，路径参数 `practiceId=pr_1`。

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "practiceId": "pr_1",
    "studentId": "stu_1",
    "courseId": "course_1",
    "courseTitle": "机器学习",
    "sessionType": "practice",
    "status": "submitted",
    "startedAt": "2026-12-10T04:00:00",
    "submittedAt": "2026-12-10T04:10:00",
    "totalScore": 8.5,
    "fullScore": 10,
    "correctCount": 8,
    "questionCount": 10,
    "items": [
      {
        "questionId": "q1",
        "type": "indefinite",
        "stem": "...",
        "options": [{"label": "A", "text": "..."}],
        "answer": [0],
        "isCorrect": true,
        "score": 1.0,
        "feedback": "正确",
        "reference": "解析..."
      }
    ]
  },
  "traceId": "t-123"
}
```

### 6. 可选视频列表 GET /api/v1/practice/available-videos?studentId=stu_1&courseId=course_1

**Request:** 无 body。

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "videos": [
      {
        "videoId": "v1",
        "title": "变量与类型",
        "durationSeconds": 1800,
        "contentMd": "# 变量与类型\n...",
        "summary": "变量定义与基本类型"
      }
    ]
  },
  "traceId": "t-123"
}
```

### 7. 销售咨询 POST /api/v1/sales/chat

**Request:**

```json
{
  "conversationId": "conv_1",
  "userId": "visitor_1",
  "message": "想学编程",
  "direction": "后端开发",
  "job": "Java 开发"
}
```

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "intent": "course_intro",
    "direction": "后端开发",
    "job": "Java 开发",
    "courses": [
      {"courseId": "c1", "title": "Java 基础", "durationMinutes": 120, "description": "..."}
    ],
    "answer": "为你推荐以下课程...",
    "leadCaptured": false
  },
  "traceId": "t-123"
}
```

### 8. 答疑提问 POST /api/v1/teaching/ask

**Request:**

```json
{
  "conversationId": "conv_2",
  "studentId": "stu_1",
  "question": "什么是多态？"
}
```

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "answer": "多态是...",
    "sources": [
      {"chapterId": "ch_1", "title": "面向对象", "headingPath": "第3章 > 多态"}
    ]
  },
  "traceId": "t-123"
}
```

### 9. 学情看板 GET /api/v1/analytics/student/{studentId}

**Request:** 无 body，路径参数 `studentId=stu_1`。

**Response:**

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "profile": {
      "courseCount": 2,
      "completedVideoCount": 8,
      "totalVideoCount": 20,
      "overallAccuracy": 0.82,
      "subjectiveAverageScore": 7.5,
      "lastActiveAt": "2026-12-10T04:00:00"
    },
    "masteryTrend": [
      {"chapterId": "ch_1", "periodDate": "2026-12-10", "accuracy": 0.8}
    ],
    "weakPoints": [
      {"chapterId": "ch_2", "chapterTitle": "异常处理", "accuracy": 0.45, "reason": "建议回看对应视频并加强练习"}
    ]
  },
  "traceId": "t-123"
}
```
