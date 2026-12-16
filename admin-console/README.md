# 码帮智 · 后台管理系统

为 `ai-assistant-platform`（码帮智教育智能体平台）适配的**独立后台管理系统**，
作为 `admin-console/` 子目录随主仓库分发。默认自动定位到仓库根目录，通过只读方式
引用主项目的 SQLAlchemy 模型、直连同一个 `ai_assistant.db`，无需硬编码机器路径。

> 设计前提：**不修改原项目的任何代码、配置和数据库结构**。
> 后台通过只读方式引用原项目的 SQLAlchemy 模型，直连同一个 `ai_assistant.db`，
> 所有新增/编辑/删除只作用于业务数据表。

管理端参考 `ruoyi-vue-pro`（yudao）管理后台的布局、菜单、表格和表单风格。
由于模板仓库内的 `yudao-ui-admin-vue3` 只有 README 与少量示例文件，本项目采用
**轻量 Vue3 + Element Plus** 自建界面，后端采用**独立 FastAPI 服务**，而不是运行完整的
Java / MySQL 体系。

---

## 1. 功能范围

| 分组 | 页面 | 能力 |
|---|---|---|
| 教学内容 | 课程管理、章节管理、视频管理、视频标注 | 列表、搜索、筛选、分页、新增、编辑、删除 |
| 学员与学习 | 学员管理、选课记录、学习进度、练习会话、题目管理、答题记录、批改回顾 | 列表、搜索、筛选、分页、新增、编辑、删除；VIP 开关、成绩/批改字段编辑；待人工批改作答补评（重算会话成绩 + 写批改回顾） |
| 售前与线索 | 线索管理、会话记录 | 列表、搜索、筛选、分页、新增、编辑、删除；线索状态、备注、VIP 上报 |
| 概览 | 运营概览 | 各业务表数量统计、最近线索、最近练习、快捷入口 |

- 登录：单管理员账号 + HMAC-SHA256 签名令牌（标准 HS256 JWT 结构），前端路由守卫。
- 统一响应：`{ code, message, data, traceId }`，沿用原项目 `docs/error-codes.md` 错误码。
- 所有列表支持 `page` / `pageSize`（最大 100），返回 `{ items, total, page, pageSize }`。
- 删除保护：主记录被关联数据引用时拒绝删除，并返回具体引用数量。
- 分组展示：会话记录按 `conversationId` 合并为会话行，答题记录与题目管理按 `practiceId`
  合并为练习行；每行可展开查看组内明细，分页/筛选作用于分组结果。

---

## 2. 目录结构

```
D:\code\ai-assistant-admin\
├── backend/                    # 独立 FastAPI 后台服务（端口 8100）
│   ├── app/
│   │   ├── main.py             # 应用入口、CORS、TraceId、健康检查
│   │   ├── config.py           # ADMIN_* 环境变量配置
│   │   ├── database.py         # SQLite 连接、busy_timeout、实际列内省
│   │   ├── models.py           # 只读引用原项目 ORM 模型
│   │   ├── resources.py        # 13 张业务表的字段/筛选/排序/关联规则
│   │   ├── crud.py             # 通用 CRUD、关联校验、时间与 JSON 转换
│   │   ├── security.py         # 登录令牌签发/校验
│   │   ├── errors.py           # 统一响应与异常处理
│   │   └── routers/            # 认证、元数据、概览、通用数据接口
│   ├── tests/                  # 临时库上的接口测试
│   ├── .env / .env.example
│   └── run.py                  # python run.py
├── frontend/                   # Vue3 + Vite + Element Plus 管理端（端口 5174）
│   ├── src/
│   │   ├── api/                # axios 封装、接口定义
│   │   ├── stores/             # 登录态、元数据
│   │   ├── layout/             # 侧边菜单 + 顶栏布局
│   │   ├── views/              # 登录、概览、通用 CRUD 页面
│   │   └── styles/
│   ├── scripts/                # 可选的浏览器冒烟脚本
│   └── package.json
├── start-backend.cmd
├── start-frontend.cmd
└── start-all.cmd
```

前端页面由后端 `/admin-api/meta` 动态驱动：字段、类型、必填、下拉来源、筛选条件都在
`backend/app/resources.py` 中定义，新增一张表通常只需补一个 `Resource`。

---

## 3. 快速启动

### 3.1 环境要求

- Python：使用原项目的 conda 环境 `assistant`（Python 3.10）
  - 默认路径：`D:\anaconda3\envs\assistant\python.exe`
  - 已包含 FastAPI / SQLAlchemy / pydantic-settings / uvicorn / pytest
- Node.js：18+（当前验证使用 Node 24 / npm 11）
- 原项目数据库：`D:\code\ai-assistant-platform\ai_assistant.db`

### 3.2 启动后端（端口 8100）

```powershell
cd D:\code\ai-assistant-admin\backend
D:\anaconda3\envs\assistant\python.exe run.py
```

或双击 `start-backend.cmd`。

验证：

- 健康检查：<http://127.0.0.1:8100/admin-api/health>
- 接口文档：<http://127.0.0.1:8100/docs>

### 3.3 启动前端（端口 5174）

```powershell
cd D:\code\ai-assistant-admin\frontend
npm install
npm run dev
```

或双击 `start-frontend.cmd`。打开 <http://127.0.0.1:5174>。

### 3.4 登录

| 项 | 默认值 |
|---|---|
| 账号 | `admin` |
| 密码 | `admin123` |

账号密码在 `backend/.env` 中通过 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 修改，修改后重启后端。

`start-all.cmd` 会同时打开后端和前端两个窗口。

### 3.5 生产/局域网部署（可选）

```powershell
cd D:\code\ai-assistant-admin\frontend
npm run build
```

将 `frontend/dist` 交给 Nginx 等静态服务器托管，并把 `/admin-api` 反向代理到
`http://127.0.0.1:8100`；SPA 需要把未匹配的前端路由回退到 `index.html`。
不要直接用 `file://` 打开 `dist/index.html`，否则接口请求没有同源代理。

---

## 4. 配置项

后端所有环境变量使用 `ADMIN_` 前缀，避免与原项目的 `DATABASE_URL` 等变量冲突。

| 变量 | 默认值 | 说明 |
|---|---|---|
| `ADMIN_HOST` | `127.0.0.1` | 监听地址 |
| `ADMIN_PORT` | `8100` | 后端端口 |
| `ADMIN_DATABASE_URL` | `sqlite:///D:/code/ai-assistant-platform/ai_assistant.db` | 直连的数据库 |
| `ADMIN_PROJECT_ROOT` | `D:/code/ai-assistant-platform` | 只读引用模型的路径 |
| `ADMIN_USERNAME` | `admin` | 管理员账号 |
| `ADMIN_PASSWORD` | `admin123` | 管理员密码（建议修改） |
| `ADMIN_TOKEN_SECRET` | 随机串 | 令牌签名密钥（上线必须修改） |
| `ADMIN_TOKEN_TTL_MINUTES` | `720` | 登录有效期（分钟） |
| `ADMIN_CORS_ORIGINS` | `http://127.0.0.1:5174,http://localhost:5174` | 允许的前端来源，`*` 表示全部 |
| `ADMIN_DB_BUSY_TIMEOUT_MS` | `30000` | SQLite 忙等待时间（并发写保护） |

修改配置后重启后端；前端通过 Vite 代理 `/admin-api` 访问后端，无需额外配置。

---

## 5. 数据与安全说明

### 5.1 与原项目的关系

- **不修改原项目代码**：`backend/app/models.py` 只把原项目加入 `sys.path` 后 import 模型，
  不写入原目录；`run.py` 设置了 `sys.dont_write_bytecode = True`，避免生成新的 `__pycache__`。
- **不修改原库结构**：后台只对业务表做行级增删改查，不执行 DDL、不建索引、不改表。
- **共享同一个 SQLite**：后台与原服务可同时运行。连接层设置了 `busy_timeout=30s` 缓解
  `database is locked`；如果原服务正在批量写入，建议短暂停写或改用 WAL 模式（由原项目实施）。
- **字段漂移自适应**：原项目模型可能领先于当前库结构。后台会内省数据库实际列并自动
  跳过不存在的列，因此旧库也能正常增删改查。原项目执行 `alembic upgrade head`
  （`0003_rubric_result` / `0004_practice_review`）后，`practice_answer.rubric_result`
  已纳管为「逐项批改证据 (JSON)」字段（元数据 key：`rubricResult`），可在答题记录编辑
  表单中查看/维护；`practice_review` 对应「批改回顾」页面。

### 5.2 写操作边界

- 已按需求实现**完整增删改查**（含删除），删除有二次确认。
- 删除前会检查关联数据，有引用时返回 `42200` 并列出各表引用数量。例如：
  - 课程：章节、视频、选课记录、练习会话；
  - 章节：视频、视频标注、学习进度、练习会话；
  - 视频：视频标注、学习进度、题目、练习会话中的视频列表；
  - 学员：选课记录、学习进度、练习会话、答题记录；
  - 练习会话：题目、答题记录、批改回顾；
  - 题目：答题记录、批改回顾；答题：批改回顾。
- 管理端直接写库会**绕过原项目的领域规则**（例如成绩合计、提交锁、批改流程）。
  修改成绩、批改状态等字段前请确认业务影响；日常运营建议只修改内容、线索、备注等字段。
- **批改口径适配**：与原项目 `scripts/regrade.py` 保持一致，`manual`（待人工批改）
  的作答不允许在新增/编辑时写入非空分数，避免产生「manual + 有分数」的非法状态。
- **人工补评**：答题记录列表中 `gradingStatus=manual` 且分数为空的记录会显示「补评」
  按钮。补评在同一个事务内：校验会话已交卷、作答确为待评、`0 <= 分数 <= maxScore`；
  更新作答分数/判对（达到满分 60% 记为判对）/状态改为 `auto`；按全部作答重算会话
  `totalScore`、`correctCount`（`fullScore` 为空时补齐）；追加一条 `practice_review`
  审计记录（`reviewId` 以 `rv_` 开头）。`operationId` 为幂等键，重放返回 `duplicate`
  且不重复改分，复用到其他作答会被拒绝。

### 5.3 同步数据提醒

`course` / `chapter` / `video` 等表来自外部课程目录同步（原项目 `sync_catalog` 任务）。
后台修改的是**本地副本**；重新执行同步任务可能覆盖本地修改。原项目代码注释中
FR-026 允许后台编辑章节/视频内容，编辑前请确认当前同步策略。

### 5.4 安全建议

- 上线前修改 `ADMIN_PASSWORD` 与 `ADMIN_TOKEN_SECRET`，不要把 `.env` 提交到仓库。
- 当前为单管理员模型，没有角色/权限/审计日志；若多人使用，请先补 RBAC 与操作日志。
- 服务默认只监听 `127.0.0.1`，如要对外提供，请放在反向代理与 HTTPS 之后，并限制来源 IP。

---

## 6. API 摘要

所有接口前缀 `/admin-api`，除登录和健康检查外都需要
`Authorization: Bearer <token>`。

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/login` | 登录，返回 token / expiresIn / user |
| GET | `/auth/me` | 当前管理员 |
| GET | `/meta` | 全部资源、字段、筛选、菜单分组 |
| GET | `/overview` | 数量统计与最近线索/练习 |
| GET | `/lookup/{resource}` | 下拉选项（`keyword`、`limit`） |
| GET | `/data/{resource}` | 分页列表（`page`、`pageSize` + 筛选参数）；`grouped=1` 时按资源分组返回（会话记录按 `conversationId`，答题记录/题目管理按 `practiceId`） |
| GET | `/data/{resource}/{pk}` | 详情 |
| POST | `/data/{resource}` | 新增（主键留空自动生成） |
| PUT | `/data/{resource}/{pk}` | 编辑（主键不可改） |
| DELETE | `/data/{resource}/{pk}` | 删除（有关联数据时拒绝） |
| POST | `/data/practice_answers/{answerId}/regrade` | 人工补评（`score`、`reviewer`、`reason`、可选 `operationId`） |
| GET | `/health` | 数据库、表、字段漂移等健康信息 |

资源 key：`courses`、`chapters`、`videos`、`video_annotations`、`students`、
`student_courses`、`video_progress`、`practice_sessions`、`practice_questions`、
`practice_answers`、`practice_reviews`、`leads`、`conversation_messages`。

时间字段在 API 中统一输出为东八区 ISO 8601（如 `2026-12-13T18:09:13+08:00`），
数据库内仍按原项目的 UTC naive 时间存储。

---

## 7. 测试与验证

### 后端测试（临时 SQLite，不触碰真实库）

```powershell
cd D:\code\ai-assistant-admin\backend
D:\anaconda3\envs\assistant\python.exe -m pytest -q tests
```

覆盖：登录/鉴权、元数据、课程 CRUD、关联删除拦截、筛选分页、线索默认值、
`practice_answer` 缺列兼容与 `rubricResult` 读写、人工补评事务/幂等/校验、
`manual` 空分约束、必填校验、下拉查询。当前结果：**11 passed**。

### 前端类型检查与构建

```powershell
cd D:\code\ai-assistant-admin\frontend
npm run build
```

### 可选的浏览器冒烟脚本

需要本机 Chrome，且前后端已启动：

```powershell
cd D:\code\ai-assistant-admin\frontend
node scripts/browser-check.mjs    # 登录、概览、列表、新增弹窗 + 控制台/404 检查
node scripts/crud-check.mjs       # 在临时库上做新增/编辑/删除（需先切到副本库）
```

`crud-check.mjs` 会真实写入数据，请先让后端指向数据库副本，例如：

```powershell
$env:ADMIN_DATABASE_URL="sqlite:///D:/code/ai-assistant-admin/.tmp/e2e.db"
D:\anaconda3\envs\assistant\python.exe run.py
```

---

## 8. 已知限制

- 单管理员账号，无角色、菜单权限、操作审计。
- 概览为轻量统计，不含图表、趋势和导出。
- 下拉选项最多加载 500 条，适合当前数据规模；超大表建议改为远程搜索。
- JSON 字段（题目内容、作答内容、溯源结果等）直接编辑原始 JSON，未做结构化表单。
- 不支持 Excel/CSV 导入导出、批量操作、软删除。
- 前端生产包中 Element Plus 体积较大，如需优化可配置按需引入与分包。
