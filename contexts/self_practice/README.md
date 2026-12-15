# self_practice · 自主练习 / 章节考试 Agent

练习闭环的**用例编排者**。自己不直接出题、不直接判分，而是通过端口调用：

- `QuestionGenerationPort` → `contexts.exam_paper_generation`（出题生产者）
- `GradingPort` → `contexts.exam_grading`（批改生产者，由仕麒负责）

## 分层

```
contexts/self_practice/
├── domain/          # 纯规则 + PracticeRepositoryPort/DTO：配额、作答、100 分制、视图
├── application/     # PracticeService：只依赖 domain 端口，不 import ORM/SQLAlchemy
├── infrastructure/  # PracticeRepository + mappers：SQLAlchemy/ORM 映射与事务
└── interface/       # FastAPI 路由、请求 schema、composition 依赖装配
```

依赖方向：`interface → application → domain ← infrastructure`。
application 只依赖 `self_practice.domain`（含端口与仓储 DTO），infrastructure 实现仓储/映射；
`.importlinter` 新增 domain/application 禁止 ORM 的契约。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/v1/practice/courses` | 已购课程（真实已购目录或本地 `student_course`；不含公共目录） |
| GET | `/api/v1/practice/available-videos` | 已购课程下的可选视频（默认全部视为已看完；含 `contentMd/summary/durationSeconds/contentMissing`） |
| POST | `/api/v1/practice/generate` | 发起自主练习 |
| POST | `/api/v1/practice/grade` | 提交判分 |
| POST | `/api/v1/practice/chapter-exam` | 发起章节考试 |
| GET | `/api/v1/practice/unfinished` | 按登录身份和 `sessionType` 查询未交卷列表，含题量及能否继续作答 |
| GET | `/api/v1/practice/{practiceId}/resume` | 校验学员与试卷状态后按原编号返回出题视图，无参考答案、解析或评分 |
| GET | `/api/v1/practice/history` | 已提交记录，`sessionType` 可选 |
| GET | `/api/v1/practice/{practiceId}` | 回顾详情 |

统一响应 `{code,message,data,traceId}`，字段与 `docs/api-contract.md` §4 对齐。

### 鉴权

所有 `/api/v1/practice/*` 接口都要求码帮主 token：

- 请求头 `Authorization: Bearer <token>`，兼容 `token` 请求头；
- 服务端用 `verify_token()` 反问码帮主 `getMemberInfo`，得到可信 `studentId`；
- 请求体/Query 里的 `studentId` 可选；传了且与 token 身份不一致 → 403/40300；
- 缺失/失效 token → 401/40100。

前端尚未接入 token 前，页面请求会被 401 拒绝；测试通过 override `get_identity`
提供假身份（见 `tests/self_practice/interface/`）。

## 关键业务规则

0. **只有已购课程可以出题/考试**：`POST /generate` 与 `POST /chapter-exam` 在配额与
   LLM 之前校验课程已购；未购买返回 403/40300，不读课件、不占配额、不调用模型。
   授权来源只认本地 `student_course`（按 token 解析出的码帮主 `studentId`）。
   外部已购目录是后端单账号数据，只用于补课程标题/内容，不能给某个登录学生授权；
   公共课程目录 `PublicMbzCourseCatalog` 同样不是已购来源。
   `generate` 的 `courseId` 可省略，此时由 `videos[].videoId`
   反推唯一课程；无法反推则 400。
1. **出题上下文以请求 `courseDocument` 为准**（需求 FR-012/FR-016）。有值时直接清洗出题，
   为空时才回退本地/外部 `contentMd`；`videos[].videoId` 用于会话归属、课程/章节解析。
   多视频合并在一次出题调用中完成；来源不明的题 `videoId` 保持 `null`，不做按序轮转。
2. **先配额后出题**：练习每日 2 次、章节考试每日 1 次，按中国时区自然日计数；
   超限直接抛 `QuotaExceededError`（HTTP 429 / 42900），不调用 LLM。
   只有出题成功才落库，失败不占次数。
3. **题目重编号**：落库前统一改为 `{practiceId}-{两位序号}`。
4. **固定 100 分制**：`self_practice.domain.points.assign_points` 按题型权重分配**整数**分值，
   题型小计用最大余数法取整，题型内余数从前往后每题 +1，总分仍精确等于 100；
   章节考试 20/5/1/1 → 2/8/10/10；缺代码题型时权重自动重分配。
5. **提交幂等**：`in_progress → submitting` 原子抢占提交锁（lease 默认 600 秒）；
   成功置 `submitted`，失败/异常释放回 `in_progress`；活跃锁内重复提交、
   已提交再次提交都返回 409 / 40910。
6. **交卷与判分**：至少作答一题。空数组、全空选择、纯空白文本、全空代码填空等归一化后
   整卷为空时返回 400/40000。旧字段 `confirmBlank=true` 不再放行。校验在抢占提交锁之前完成，
   不写入作答，不影响学情，学生可补答后重新提交。部分漏答仍按单题 0 分处理。
   模型超时等可降级错误转人工复核；损坏快照返回 500/50000，不转人工。
7. **章节考试**：请求 `videos[].summary` 优先；为空时回退外部课程接口的 `summary`，
   仍为空返回 40000「该章节暂无可考内容」。`chapterId/courseId` 校验同时使用本地缓存
   与外部接口元数据；单章节固定 20/5/1/1（无代码块 20/5/0/1），补题不足 503/50001。
8. **批改生产者未交付**：`composition.dependencies.grading_adapter_dep` 把
   `RuntimeError` 转成 50001，提交判分返回明确的 503；判分装配不再依赖出题端口。
9. **自主练习章节归属**：仅当请求的全部视频都能在本地缓存或外部已购目录核验、
   章节 ID 非空白且一致时，才记录会话章节。否则保留题目自身的来源，
   无来源题只计入学情总体成绩。
10. **身份以 token 为准**：`get_identity` 从请求头校验 token 并解析 `studentId`；
    出题/考试准入、已购查询、会话归属和读侧查询都使用该值，不再信任客户端自报值。

## 与外部课程接口的关系

`infrastructure/mbz_course_client.py` 直接调用 mbz-edu 的：

- `POST /educenter/member/login`：账号密码登录，获取 token；
- `POST /eduservice/coursefront/getUsersCourseList/{page}/{size}`：读取当前账号的已购课程视频。

启用条件（环境变量或 `.env`）：

- `MBZ_MEMBER_MOBILE` + `MBZ_MEMBER_PASSWORD`：登录获取 token；
- 或 `MBZ_TOKEN`：直接使用现成 token（联调用）；
- 可选 `MBZ_BASE_URL`（默认 `https://www.mbz-edu.cn`）、`MBZ_TOKEN_HEADER`（默认 `token`）、
  `MBZ_PAGE_SIZE`（默认 8）。

无论是否配置凭据，已购授权都只查本地 `student_course`：

- `GET /practice/courses` 返回该学员的已购课程；没有记录返回空列表；
- `GET /practice/available-videos` 只返回已购课程下的视频；
- `POST /generate` / `POST /chapter-exam` 对未购课程返回 403/40300。

未配置凭据时 `get_course_client()` 返回 `None`，且 `create_app` 不再注入公共目录，
视频内容回退本地 `video` 表；配置凭据时外部目录只用于补标题/内容。

回退与数据来源：

- `available-videos`：外部接口可用时优先返回外部视频（按 `courseId` 过滤）；未配置、
  请求失败或该课程无数据时回退本地 `video` 表。不论来源，都只返回已购课程视频；
  `contentMissing=true` 表示该视频没有 `contentMd` 缓存。
- `courses`：只返回本地 `student_course`；标题为空时用外部已购目录补标题。
  外部目录、公共目录都不参与授权。
- 练习出题：请求 `courseDocument` 优先；为空时用本地 `video.contentMd`，再回退外部接口的
  `courseDocument`；部分视频缺失写 `warnings`，全部缺失 404/40410。
- 章节考试：请求 `summary` 优先；为空时回退外部接口的 `summary`；单章节校验同时使用
  本地与外部 `chapterId`。
- 外部接口的 `duration` 是秒（浮点），统一四舍五入为 `durationSeconds`；`summary` 和
  `courseDocument` 是教研在视频侧预置的内容。
- 真实已购目录使用后端配置的单一账号，不按 `studentId` 区分，因此只能用于补
  标题/内容；课程是否已购只查本地 `student_course`（按登录学生的码帮主 user id）。
  生产需用 `scripts/sync_purchased_courses` 把每个学生的已购记录同步到该表。

本地自动化测试用 `FakeHttp` 覆盖 JSON 解析；外部接口可用、未配置凭据、请求失败三种场景
需要真实 MBZ 账号在联调环境验证。

## 测试

```powershell
python -m pytest tests/self_practice -q
python -m ruff check contexts/self_practice tests/self_practice
lint-imports
```

测试用 `FakeQuestionGen` / `FakeGrading` 直接注入端口，不触网、不写开发库。
