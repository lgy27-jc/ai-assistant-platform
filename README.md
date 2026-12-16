# 码帮智 · 教育智能体平台

基于 **FastAPI + DDD 限界上下文 + 端口与适配器（六边形）** 的模块化单体。

> 团队唯一口径。接口字段见 [docs/api-contract.md](docs/api-contract.md)，端口语义见
> [docs/port-contract.md](docs/port-contract.md)，错误码见 [docs/error-codes.md](docs/error-codes.md)。

---

## 1. 60 秒启动（conda assistant · 真实 DeepSeek）

```powershell
conda activate assistant
python -m pip install -r requirements.txt
python -m scripts.check_llm          # 验证真实 DeepSeek（会发一次极短请求）
$env:PYTHONUTF8 = "1"                # Windows：避免 alembic.ini 注释按 GBK 读取报错
alembic upgrade head                 # 已有旧库必须先迁移（新库可跳过）
python -m scripts.seed_demo          # 演示数据，可重复执行
uvicorn api.main:app --reload        # http://127.0.0.1:8000/docs
```

- **拉代码后先迁移**：`create_all()` 只建缺失的表，**不会给已有表补新列**。旧库需
  `alembic upgrade head`（先 `copy ai_assistant.db ai_assistant.db.bak` 备份）；迁移后用
  `alembic current` 确认是 `0004_practice_review (head)`。数据可丢弃时直接
  `python -m scripts.seed_demo --reset`。开发服务启动时会做结构检查，缺列会明确报错并提示迁移。
- 企业级基线：**默认调用真实 DeepSeek**，删除 `auto → Fake` 回落；没 key 时启动日志报错、LLM 接口 503。
- `FakeLLMAdapter` 只用于 pytest（`tests/conftest.py` 通过 `llm_dep` 注入），不进入开发/生产链路。
- 开发与部署**统一使用 SQLite + Milvus Lite**，不部署 MySQL（见 §9）。

健康检查：`GET /health` 返回环境、版本、DB 状态、`llmProvider`、`llmConfigured`。

---

## 2. 当前状态

| 能力 | 状态 |
|---|---|
| 单元/契约测试 | **K01 作为正常回归用例，测试数以当前分支检查结果为准**（conda assistant） |
| 架构约束 | **7 contracts kept**（`lint-imports`） |
| 数据模型 | 12 张表；`practice_question.points` 存 100 分制每题满分 |
| 演示数据 | 4 课程 / 5 章节 / 10 视频 / 2 学员 / 3 次练习 / 4 条会话 |
| 契约 | API v1.5.1、端口 v1.5、错误码、联调、领域清单 |
| 跨上下文装配 | `composition/`（注入 LLM，测试可 override） |
| 部署骨架 | Dockerfile / docker-compose（SQLite 单库，无 MySQL）/ Nginx / Alembic / GitHub Actions CI/CD |

---

## 3. 环境基线

| 项 | 值 |
|---|---|
| Python | **3.10**（conda env `assistant`：`C:\Users\Windows\.conda\envs\assistant\python.exe`） |
| Web | FastAPI 0.162.5 / Starlette 1.7.0 / Uvicorn |
| 数据 | SQLAlchemy 2.0.59；开发与部署统一 SQLite（无 MySQL 服务） |
| LLM | `openai` SDK 2.x 直连 DeepSeek（**不依赖 langchain**） |
| 向量 | Milvus Lite 3.2.2 + sentence-transformers 6.3；开发 BGE-M3，2G 服务器用 `bge-small-zh-v1.5` |
| 质量 | pytest 8.4 / pytest-cov 7.1 / import-linter 2.15 / ruff 0.17 |

**一键检查（必须已 `conda activate assistant`）：**

```powershell
.\scripts\check.cmd
```

> 脚本设置 `PYTHONUTF8=1`；不要用系统 Python 3.10 跑（依赖在 conda 环境里）。

**本地前端调试：**

```powershell
python -m scripts.preview_frontend --frontend-only
# 另开终端启动后端：uvicorn api.main:app --reload
```

本地预览默认请求 `http://127.0.0.1:8000/api/v1`。也可按[前端说明](frontend/README.md)同时启动前后端。

**课程与向量库本地准备：**

```powershell
python -m scripts.sync_mbz_catalog
# 先停后端再执行；Milvus Lite 同一时间只允许一个进程
python -m contexts.teaching_assistant.infrastructure.ingest
```

> Windows 项目路径含中文时，Milvus Lite/faiss 建索引会失败；请把 `.env` 的
> `MILVUS_URI` 指向纯 ASCII 路径，例如 `C:\Users\Windows\mbz-data\milvus.db`。
>
> **`MILVUS_URI` 指向的目录是助教向量库，不是缓存**：清理 `*.db` / `__pycache__` 时
> 绝对不要删除它。删掉后助教检索不到任何课件，会固定回答「无法回答」。
> 误删后执行 `python -m contexts.teaching_assistant.infrastructure.ingest` 重建
> （CPU 上约需 10–20 分钟，BGE-M3 首次运行还要下载约 2GB 模型）。

---

## 4. 目录

```
ai-assistant-platform/
├── api/               # create_app、异常、健康检查、路由聚合（组长）
├── composition/       # 跨上下文组合根：出题/批改适配器 + FastAPI 依赖（组长）
├── contracts/         # 跨上下文公共契约：题目/批改端口与 DTO（组长）
├── contexts/          # 7 个业务上下文（组员各自负责）
├── shared/            # 公共能力：config/db/llm/memory/vector/web/http/observability（组长）
├── data/              # 课件、FAQ、课程树
├── scripts/           # seed_demo.py、check_llm.py、check.cmd
├── docs/              # 契约与开发指南
├── frontend/          # A 方案静态课程平台（方案 B 已移除）
├── admin-console/     # 独立后台管理系统（Vue3 + FastAPI 8100，直连同一 db，FR-025~035）
└── tests/             # conftest + 领域测试 + 契约测试
```

> **后台管理系统**：`admin-console/` 是独立子服务（后端 8100 + Vue3 前端 5174），
> 通过 `ADMIN_PROJECT_ROOT` 自动定位仓库根、只读引用主项目模型并直连 `ai_assistant.db`，
> 不侵入主项目代码。本地启动：`admin-console/start-all.cmd`；详见 `admin-console/README.md`。

---

## 5. 公共能力速查

### 5.1 依赖注入

```python
from shared.infrastructure.dependencies import DbSession, LLM, LazyLLMDep, Memory, Embeddings

def chat(payload: ChatRequest, db: DbSession, llm: LLM, memory: Memory) -> dict:
    ...
```

| 别名 | 用途 |
|---|---|
| `DbSession` | 数据库会话（**不自动 commit**） |
| `LLM` | `LLMPort`，测试 override 成 Fake |
| `LazyLLMDep` | 按需初始化 LLM；学情无薄弱章/模型不可用时不阻断 |
| `Memory` | 多轮状态，key 建议加 `sales:` 前缀 |
| `Embeddings` | BGE-M3 / Fake |

> 学员身份按需求放在 body/query 的 `studentId`，不定义请求头。

### 5.2 响应 / 分页

```python
from shared.infrastructure.web import ok, page_params, PageQuery, PageResult, paginate_query

return ok({"practiceId": pid}).model_dump()
```

- 统一信封 `{code,message,data,traceId}`；
- 分页仅助教会话列表/消息使用：`?page=1&pageSize=20`；
- 练习历史按需求返回 `{sessions:[...]}`。

### 5.3 LLM JSON

```python
from shared.infrastructure.llm.json_chat import chat_json, chat_json_required
data = chat_json(llm, prompt, schema=MyModel)           # 失败重试 1 次，最终 None
```

### 5.4 并行

```python
from shared.common.util.concurrency import parallel_map
result = parallel_map(videos, lambda v: gen.generate_by_video(...), timeout=90)
```

### 5.5 向量库

```python
from shared.infrastructure.vectorstore import build_collection, search_similar, drop_collection
```

### 5.6 外部 HTTP

```python
from shared.infrastructure.http import HttpClient
with HttpClient(settings.course_api_base_url, timeout=5, retries=1) as client:
    data = client.try_request_json("GET", "/getAllSubject")   # 失败返回 None
```

### 5.7 时间 / ID / 脱敏

```python
from shared.common.util import new_id, to_api_time, to_date_str, mask_phone
```

### 5.8 SSE（可选）

```python
from shared.infrastructure.web import sse_event, sse_response
```

### 5.9 测试 fixture

```python
def test_xxx(client, db_session, fake_llm):
    body = client.post("/api/v1/...", json={...}).json()
    assert body["code"] == 0
```

> 批改使用 `LazyLLMDep`：测试若只 override `llm_dep`，不会影响延迟加载；
> 需要同时 override `lazy_llm_dep`（`tests/conftest.py` 已这样做）。

### 5.10 固定 100 分制分配

```python
from shared.common.util.scoring import allocate_points_for_types

points = allocate_points_for_types(
    [q.type for q in questions],
    total=settings.total_score,          # 100
    weights=settings.score_weights,      # 40/40/10/10
)
# 章节考试 20/5/1/1 -> 2/8/10/10；缺 code 时权重自动重分配，总和仍 100
```

### 5.11 跨上下文装配（只给 self_practice）

```python
from composition.dependencies import grading_adapter_dep, question_adapter_dep
```

**不要**自己 import `exam_paper_generation` / `exam_grading`。

### 5.12 外部课程与销售配置（2026-12-12 实测更新）

- **已购模式（配置了 MBZ 凭据时自动启用）**：组长在 `api/main.py` 注入
  `composition/purchased_catalog.py`。实测码帮主学院真实响应：
  `POST /educenter/member/login` 返回 `data.token`；
  `POST /eduservice/coursefront/getUsersCourseList/1/8` 返回 `data.items`，
  每项是**课程级**对象（id/title/duration/lessonNum），不是视频行；
  视频必须再调 `GET /eduservice/coursefront/getFrontCourseInfo/{courseId}`
  取 `data.videoList`（含 `duration` 秒、`summary`、`courseDocument`）。
  组员原 `MbzCourseClient` 按旧假设解析 `videoList`，会返回 0 门课且视频无正文；
  组长侧适配器修正此问题，**未改组员代码**。
  token 与课程快照各缓存 30 分钟；一次登录覆盖整个进程，避免多次登录触发风控。
- **公共目录（无凭据）**：注入 `composition/course_catalog.py`，免登录拿真实课件内容，
  但不代表"已购"，仅适合演示/联调。
- 开关：`MBZ_PUBLIC_CATALOG_ENABLED=false` 关闭装配（测试默认关闭）；
  `MBZ_TOKEN` / `MBZ_MEMBER_MOBILE` + `MBZ_MEMBER_PASSWORD` 任一存在即走已购模式；
  `MBZ_TOKEN_TTL_MINUTES` 控制 token 缓存（默认 30 分钟）。
- **生产已购数据同步**：真实学生需要有 `student_course` 已购记录才能出题/考试。
  用 `python -m scripts.sync_purchased_courses --student-id stu_1`（凭据走 `MBZ_*`
  环境变量）或多个学生用 `--mapping students.json`，从码帮主已购接口拉取并幂等
  写入 `student_course`；`--purge-missing` 才删除接口已不再返回的记录（默认只增不改）。
- 销售本地演示建议 `SALES_FAQ_MODE=markdown`；完整变量见 [.env.example](.env.example)。
- 真实数据冒烟：`MBZ_LIVE_SMOKE=1 pytest tests/composition/test_live_mbz_smoke.py -q`；
  快速检查：`python -m scripts.check_llm`（真实 DeepSeek）、`python -m scripts.check_mbz`（课程目录）。
- 2026-12-12 实测结论：账号可正常登录；`/practice/generate` 用真实已购课件 +
  真实 DeepSeek 生成 14 题（indefinite / essay / scenario），链路可用。

---

## 6. 开发一个领域（5 步）

1. **domain**：纯函数 + 值对象 + 端口；先写测试。
2. **application**：用例编排；LLM 用 `LLM`，JSON 用 `chat_json`，并行用 `parallel_map`。
3. **infrastructure**：仓储/适配器；分页 `paginate_query`；外部 HTTP `HttpClient`。
4. **interface**：`router = APIRouter()`（不要加 prefix）、schema、`Depends` 装配。
5. **README + 自检**：`contexts/<name>/README.md`，跑 `.\scripts\check.cmd`。

详见 [docs/domain-checklist.md](docs/domain-checklist.md)。

---

## 7. 契约要点

| 主题 | 约定 | 详见 |
|---|---|---|
| 响应 | `{code,message,data,traceId}` | api-contract §0 |
| 时间 | 带时区 ISO，`+08:00` | api-contract §0 |
| 身份 | body/query 的 `studentId` | api-contract §0.2 |
| 练习路径 | `/practice/generate`、`/practice/grade`，**无别名** | api-contract §4 |
| 历史 | `{sessions:[...]}` | api-contract §4.5 |
| 分值 | **固定 100 分制**：选择40/论述40/代码10/场景10，缺题型自动重分配 | port-contract §5 |
| 错误码 | 40000 / 40410 / 40910 / 42900 / 50001 | [docs/error-codes.md](docs/error-codes.md) |

路由前缀由 `api/routes` 统一加；静态路由写在 `{id}` 之前。

---

## 8. 演示数据

| 数据 | ID |
|---|---|
| 学员 | `stu_1`（VIP）、`stu_2` |
| 课程 | `c_python` / `c_java` / `c_frontend` / `c_db` |
| 已学视频 | `v_py_1` ~ `v_py_4`、`v_fe_1` |
| 练习 | `pr_demo_1`、`pr_demo_3`、`pr_demo_2`（章节考试） |
| 会话/线索 | `conv_demo_sales`、`conv_demo_teaching`、`lead_demo_1` |

`pr_demo_2` 的 `ch_py_2` 正确率为 0，用于演示薄弱点归因。

---

## 9. 部署与 CI/CD（SQLite，无 MySQL）

### 9.1 目标机器（2 核 2G）

- 只需安装 Docker 24+ 与 Docker Compose V2，开放 80 端口（SSH 仅给自己）。
- 后端与 Nginx 两个容器；SQLite 与 Milvus Lite 数据落在命名卷 `backend_data` 的 `/data`。
- 后端容器只开 **1 个 uvicorn worker**，启动前跑 `alembic upgrade head`。
- 前端是原生静态站点，已打进 Nginx 镜像，服务器不需要 Node，也不需要 clone 前端源码。
- **Embedding 策略**：开发机可用 BGE-M3（约 2.3GB）；2G 服务器用 `BAAI/bge-small-zh-v1.5`
  （约 100MB），通过 `EMBEDDING_MODEL` 切换；不同维度的向量集合名自动隔离，不会混库。
  首次部署需要在服务器上重建向量库：
  ```bash
  docker compose exec backend python -m contexts.teaching_assistant.infrastructure.ingest
  ```

### 9.2 GitHub 仓库准备

Settings → Secrets and variables → Actions，添加 Repository secrets：

| Secret | 说明 |
|---|---|
| `SERVER_HOST` | 服务器公网 IP |
| `SERVER_USER` | SSH 用户名 |
| `SERVER_SSH_KEY` | SSH 私钥（建议专用部署用户） |
| `SERVER_PORT` | SSH 端口，默认 22 可不填 |
| `DEPLOY_PATH` | 服务器部署目录，如 `/opt/ai-assistant` |
| `DEEPSEEK_API_KEY` | 真实 DeepSeek Key（写入服务器 compose 环境变量） |
| `MBZ_TOKEN` | 可选：已购课程 token；不填则走公共目录 |

`GITHUB_TOKEN` 由 Actions 自动提供，用于推送 GHCR 镜像；Settings → Packages 需允许
`GITHUB_TOKEN` 读写 packages。仓库需为 Private 时，服务器 `docker login ghcr.io`
使用 workflow 内注入的 token 完成。

CI：`.github/workflows/ci.yml` 对所有 push/PR 跑 pytest、lint-imports、ruff、前端 Node 测试。
CD：`.github/workflows/cd.yml` 在 push `main` 后构建 backend/nginx 镜像推到 GHCR，
再 SSH 到服务器写 `compose.yaml`、`docker compose pull/up`，最后访问 `/api/v1/health` 验收。

### 9.3 服务器一次性准备

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-plugin curl
sudo systemctl enable --now docker
sudo mkdir -p /opt/ai-assistant && sudo chown -R $USER:$USER /opt/ai-assistant
```

之后只需在 GitHub 点 push/re-run，CD 会完成部署。本地等价验证：

```bash
docker compose config       # 校验配置
docker compose up -d --build
curl http://127.0.0.1/api/v1/health
```

- `alembic upgrade head` 已写入 Dockerfile CMD（幂等，SQLite 迁移脚本在 `alembic/versions/`）；
- 修改模型后用 `alembic revision --autogenerate` 生成迁移；
- 开发阶段**不需要**启动 Docker。

---

## 10. 分工与边界

| 成员 | 后端领域 | 前端 |
|---|---|---|
| 组长 | `shared` / `api` / `composition` / 契约 / 数据 / 测试基座 | 前端规范 |
| 家俊 | `sales_assistant` | 对话页（营销） |
| 承丞 | `teaching_assistant` | 对话页（答疑） |
| 志豪 | `self_practice` + `exam_paper_generation` | 自主练习页 + 章节考试页 |
| 仕麒 | `exam_grading` + `learning_analytics` | 学情看板页 |

**边界**：组员只改 `contexts/<自己>/**`、`tests/<自己>/**`、自己的 README；
`shared`、`api`、`composition`、模型、契约由组长改（提 issue）。

---

## 11. 常见问题

| 现象 | 处理 |
|---|---|
| 调 LLM 报 503 | `python -m scripts.check_llm`；看启动日志与 `/health.llmConfigured` |
| `lint-imports` 崩 | 用 `.\scripts\check.cmd`（设了 `PYTHONUTF8=1`） |
| `table practice_answer has no column named rubric_result` | 旧库未迁移：先备份 `ai_assistant.db`，再 `$env:PYTHONUTF8=1; alembic upgrade head`；或数据可丢弃时 `python -m scripts.seed_demo --reset` |
| alembic 报 `UnicodeDecodeError` | Windows GBK 读取 ini 所致，先设 `$env:PYTHONUTF8=1`（脚本 `scripts/check.cmd` 已设） |
| 用了系统 Python | 先 `conda activate assistant`；依赖不在系统 Python 里 |
| Milvus 报 Illegal uri | `MILVUS_URI=./milvus.db`，不要写 Windows 绝对路径 |
| 首次 RAG 卡住 | 下载 BGE-M3（约 2GB）；联调可临时 `EMBEDDING_PROVIDER=fake` |
| 清空数据 | `python -m api.init_db --reset` 或删 `ai_assistant.db` |
| 42900 | 练习 2 次 / 考试 1 次已用完（中国时区 00:00 边界） |

---

> 当前部署口径以 §9 为准：SQLite 单库、无 MySQL、2G 服务器用小 Embedding 模型、GitHub Actions 自动部署。
> 下表为历史阶段记录。

## 12. 历史变更（v1.4；v1.5 公共层见 docs/api-contract.md）

| 类别 | 内容 |
|---|---|
| LLM | 默认真实 DeepSeek；删除 auto→Fake；改用 `openai` SDK 直连，移除 langchain 依赖 |
| 契约 | 路径只用 `generate/grade`（无别名）；`studentId` 在 body/query；历史 `sessions` |
| 分值 | 固定 100 分制回到 shared：`Question.points` + `practice_question.points` + `Settings.total_score/score_weights`；共享分配器保证总和 100 |
| 范围 | Docker/Alembic/MySQL/Nginx 配置保留；开发期只用 SQLite，上线直接用 |
| 兼容 | 适配 FastAPI 0.162 的 `_IncludedRouter`（测试改用 OpenAPI/真实请求） |
| 环境 | 按 conda `assistant`（Python 3.10）验证；K01 作为正常回归用例，测试数以当前分支检查结果为准 / 7 contracts |

---

## 13. 已按你的答复执行

| 你的意见 | 落地 |
|---|---|
| 必须真实 DeepSeek | 默认 deepseek，无 key 503；实测 `[成功] 正常` |
| Python 统一 3.10 | README/检查命令均以 conda `assistant` 为准 |
| 固定 100 分制 | shared 定义总分为 100、题型权重 40/40/10/10；`Question.points`/`PracticeQuestion.points` 由共享分配器赋值，批改按该分值给 maxScore |
| 按需求、不要别名 | 只保留 `/practice/generate`、`/practice/grade` |
| 身份按需求 | body/query `studentId`，无自定义头 |
| 后台先不做 | `/api/v1/admin` 仅保留前缀 |
| 上线再迁移 | Docker/Alembic/MySQL 保留；开发用 SQLite，上线执行迁移 |
| requirements 的 langchain | 直接移除 langchain-openai/core，改 `openai` SDK |

---

## 14. 文档索引

- [docs/api-contract.md](docs/api-contract.md)
- [docs/port-contract.md](docs/port-contract.md)
- [docs/error-codes.md](docs/error-codes.md)
- [docs/integration.md](docs/integration.md)
- [docs/domain-checklist.md](docs/domain-checklist.md)
- [CONTRIBUTING.md](CONTRIBUTING.md)
