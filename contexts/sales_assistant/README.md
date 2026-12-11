# 售前咨询 Agent

从游客咨询到课程推荐、留资和派单。独立 Vue 3 + TypeScript 演示和后端代码均在此目录内。

## 咨询流程

DeepSeek 读取本轮脱敏问题、当前会话上一轮的一问一答和已核实的业务状态，决定补充上下文、查资料、办理业务或直接回复。Python 执行允许的工具，再把结果交给模型选择下一步或用小聪的口吻回复。RAG 检索 FAQ，ReAct 的工具循环也可查询方向、岗位、课程和课时。会话归属、原消息的重放检查以及留资入库由 Python 与 SQLite 执行。

模型提示、工具次数、历史截断上限、就业口径和演示人工号码在 `assistant-policy.json`。可用 `SALES_SUPPORT_PHONE` 覆盖人工号码。完整历史仍写入 `conversation_message`，只有最新一轮进入模型上下文。网页刷新或点击「新会话」生成新的会话 ID。

聊天界面统一将服务端异常显示为「抱歉，小聪暂时无法回复，请稍后再试。」，并展示可用的追踪 ID。API 同时提供错误码和追踪 ID。

## 本地运行

在仓库根目录启动后端。使用项目的 Python 3.10 `assistant` 环境，并按仓库 README 配置 DeepSeek。

`ENVIRONMENT=dev` 且使用 SQLite 时，后端启动会自动创建售前演示表。其他配置向售前演示接口发起请求时会收到 `404`。只测试聊天时，在仓库根目录运行以下命令，数据会保存到售前目录。

```sh
DATABASE_URL=sqlite:///./contexts/sales_assistant/sales-demo.db \
SALES_FAQ_MODE=markdown PYTHONDONTWRITEBYTECODE=1 \
python -m uvicorn api.main:app --reload
```

展开 `POST /api/v1/sales/chat`，点击 **Try it out**，执行请求体中预填的「首次打招呼」示例。[Swagger](http://127.0.0.1:8000/docs)

完整演示还需要示例课程和演示销售名单。在仓库根目录执行以下命令。

```sh
conda activate assistant
export PYTHONDONTWRITEBYTECODE=1
export DATABASE_URL=sqlite:///./contexts/sales_assistant/sales-demo.db
export SALES_FAQ_MODE=markdown
python -m scripts.seed_demo
python -m contexts.sales_assistant.infrastructure.init_demo
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

另开终端，在仓库根目录启动 Vue。使用 Node.js 22.18 或更新版本。

```sh
cd contexts/sales_assistant/frontend
npm install
npm run dev -- --host 127.0.0.1
```

打开 [游客咨询演示](http://127.0.0.1:5173)，点击「想学编程」，回复 `3`，选择「Python 后端工程师」，再发送一个演示手机号 `13800008123`。可点「新会话」选择另一个方向后重新发送同一手机号，也可切换 JSON 和 SSE 验证同一套业务结果。断流后点击「重试」时，前端沿用原消息 ID。

## 接口与存储

`POST /api/v1/sales/chat` 由平台路由聚合器挂载。保留 v1.4 的请求字段和统一响应信封。前端用 `Accept: text/event-stream` 选择 SSE，`meta`、`delta`、`done` 和 `error` 使用共享封装。增量的内容来自已提交答复，`done.data` 提供完整表格和回执。

**本地联调扩展，正式接口字段由组长确认。** `clientMessageId` 用于重试，`selection` 含 `tableId` 和 `itemId`，响应扩展含 `table`、`faqSources`、`handoffAvailable`、`handoffRecorded`。`interface/schemas.py`、`interface/routes.py` 和 `frontend/src/api.ts` 是对应联调点。表格快照保存于 `ConversationMessage.meta`，用助手消息 ID 找回原始选择。

**SQLite 演示专用，正式迁移由组长确认。** `infrastructure/demo_tables.py` 使用独立元数据，提供会话归属、幂等键、联系方式唯一键、留资明细、销售名单、轮询游标、当前负责人和跟进历史。`interface/routes.py` 在开发环境启动时复用 `init_demo.py` 的建表函数。手动运行 `init_demo.py` 可以补充两位演示销售，已有销售记录会保留。留资、派单、会话双方消息和可重放回执在一个 SQLite 事务中提交，只有提交成功才发送「已登记」。正式迁移需由组长确认建表、旧联系方式回填、唯一约束、角色装配及 MySQL 并发验证。

访客明确要求转人工或询问人工电话时，应用记录意向并给出演示号码供访客自行拨打。销售后台用例和 VIP 对接为保留方案，未接入接口。真实课程接口的字段和鉴权仍需课程平台对接方确认。外部课程接口异常时，使用本地课程树与已同步的课程，并提示「课程信息稍后同步」。无匹配时返回空课程列表，访客未拒绝留资时可引导其留下联系方式。

## FAQ 索引与验证

本地启动示例用 BM25 检索真实 `data/faq.md`，查询词由模型结合当前对话整理。取消 `SALES_FAQ_MODE=markdown` 后在线走共享 BGE-M3 和 Milvus 稠密检索。先设置可用的 `MILVUS_URI` 和模型权重，再构建候选集合。

```sh
python -m contexts.sales_assistant.infrastructure.build_faq --candidate sales_faq_demo_v1
```

候选集合通过报名与试听校验后，由部署方更新 `FAQ_COLLECTION`。上一集合继续可用。`infrastructure/hybrid.py` 提供 BM25、RRF 和本地精排。RRF 和本地精排为保留方案，未接入接口。

```sh
python -m pytest -p no:cacheprovider contexts/sales_assistant/tests
ruff check --no-cache contexts/sales_assistant
lint-imports --no-cache
npm --prefix contexts/sales_assistant/frontend test
npm --prefix contexts/sales_assistant/frontend run build
```

营销测试放在本目录，需显式运行。测试使用临时 SQLite 和注入的模型替身，覆盖编号、名称与点击等价，JSON/SSE 重放，并发留资，事务失败，销售轮询、跟进重开和权限。
