# 领域开发清单（组员照做即可）

> 目标：不用问组长，也能在 1 天内把一个领域从 0 跑到可联调。
> 公共层能力见 `README.md` 的「公共能力速查」，契约见 `docs/api-contract.md` / `docs/port-contract.md`。

## 0. 开工前 10 分钟

```powershell
.\scripts\check.cmd                 # 先确认基线绿（pytest + lint）
python -m scripts.check_llm          # 确认真实 DeepSeek 连通（无 key 会明确报错）
python -m scripts.seed_demo          # 写入演示数据（可重复执行）
uvicorn api.main:app --reload        # 起服务，打开 /docs 看接口
```

- 读一遍自己的契约段落；
- 确认自己的目录：`contexts/<domain>/{domain,application,infrastructure,interface}`；
- 确认测试目录：`tests/<domain>/`。

## 1. domain（纯规则，先写测试）

- 只放纯函数、值对象、端口 Protocol；
- **不 import** fastapi / sqlalchemy / httpx / 其他上下文；
- 每个规则函数先写测试（`tests/<domain>/test_*.py`）。

可用：`shared.common.util`（id/time/string/json/concurrency）、`AppException` 子类。

## 2. application（用例编排）

- 通过构造参数接收端口（仓储 / LLM / 外部服务），不要 new 具体实现；
- LLM 一律注入 `LLMPort`；JSON 输出用 `chat_json`；
- 并发用 `parallel_map`；
- 事务：仓储内部 commit，或由 service 统一 commit（二选一，领域内保持一致）。

可用：`LLMPort`、`chat_json`、`parallel_map`、`MemoryPort`、`PageResult`。

## 3. infrastructure（仓储/适配器）

- 仓储构造函数接收 `Session`；
- 查询用 SQLAlchemy 2.x `select(...)`，分页用 `paginate_query`；
- 向量库只用 `build_collection` / `search_similar` / `drop_collection`；
- 外部 HTTP 用 `HttpClient`（超时 + 重试 + 降级）。

可用：`DbSession`、`paginate_query`、`vectorstore`、`HttpClient`。

## 4. interface（路由 + schema + 装配）

```python
from fastapi import APIRouter, Depends
from shared.infrastructure.dependencies import DbSession, LLM, Memory
from shared.infrastructure.web import ok, page_params, PageQuery

router = APIRouter()   # 不要加 prefix！前缀由 api/routes 统一加

@router.post("/chat")
def chat(payload: ChatRequest, db: DbSession, llm: LLM) -> dict:
    result = service.handle(payload, llm)
    return ok(result.model_dump()).model_dump()
```

- 路由只做：参数校验 → 调 service → 包 `ok()`；
- 失败抛 `AppException` 子类，不要手写错误 JSON；
- 路由函数保持 `def`（同步），FastAPI 会放线程池，LLM 阻塞不拖住事件循环。

## 5. 测试（用组长给的 fixture）

```python
def test_start_practice(client, db_session, fake_llm):
    response = client.post("/api/v1/practice/generate", json={"studentId": "stu_1", ...})
    assert response.json()["code"] == 0
```

- `client`：已 override `db_dep`/`llm_dep`；
- `db_session`：内存库，可预置数据；
- `fake_llm`：可设 `responses` 或 `responder`；
- 不要在测试里连 `./ai_assistant.db`、不要真的调 DeepSeek。

## 6. README + 自检

每个领域补 `contexts/<name>/README.md`：职责、分层、端口、API、测试命令。

```powershell
.\scripts\check.cmd
python -m pytest tests/<domain> -q
```

## 7. 按领域速查

| 领域 | 负责人 | 必读契约 | 主要 shared 能力 | 注意点 |
|---|---|---|---|---|
| sales_assistant | 家俊 | api-contract §1 | LLM、Memory、HttpClient、Lead/ConversationMessage、chat_json、sse | 多轮记忆 key 加 `sales:` 前缀；外部接口失败要降级；`clientMessageId`/`selection`/`table`/`faqSources`/`handoff*` 为已批准的联调扩展；SQLite demo 表不进入共享模型/迁移 |
| teaching_assistant | 承丞 | api-contract §2 | vectorstore、LLM、sources 字段、page_params、`teaching_relative_score_floor` | 溯源写进 `ConversationMessage.sources`；绝对阈值用 `teaching_score_threshold`，相对下限用 `teaching_relative_score_floor`；conversationId 必须按学员校验归属；模块专属 ingest 留 `infrastructure/ingest.py`，运维脚本放 `scripts/` |
| self_practice + exam_paper_generation | 志豪 | port-contract 全文、api-contract §4 | composition 依赖、配额边界、Practice* 模型、100 分制分配器 | 先配额后出题；题目重编号；单次合并出题；contentMd→courseDocument 兜底；不按视频并行；落库前分配 points |
| exam_grading + learning_analytics | 仕麒 | port-contract §3-§7、api-contract §3 | 判分口径、Numeric 分数、page_params、to_api_time、LazyLLMDep | `gradingStatus`、`isCorrect` 语义；只统计 auto+有效分；不展示视频完成数/进度 |

## 8. 不要做

- 不要改 `shared/`、`api/`、模型、契约文件（需要就提 issue）；
- 不要跨上下文 import（lint 会拦）；
- 不要在路由里写业务逻辑或直接 commit；
- 不要在 domain 里 import SQLAlchemy / FastAPI；
- 不要自己加 `/api/v1/...` 前缀；
- 不要手写 `{"code":0,...}`，统一 `ok()`。