# 售前咨询 Agent

从游客咨询到课程推荐、留资和派单。浏览器入口是[码聪学主站的小聪助手](../../frontend/README.md)。

## 咨询流程

服务先核对会话归属和消息回执，再按需初始化模型。点击、表格纯序号、唯一匹配的选项名称、当前分级名称和独立的长数字课程 ID 由后端直接校验。自然语言提问由 DeepSeek 结合本轮脱敏问题、同一访客在此会话的近期问答、当时展示的编号和当前选择来判断意图。工具能查询课程、计算课时、检索 FAQ、登记意向和提供人工电话。

| 代码位置 | 职责 |
| --- | --- |
| `interface/` | 组装共享依赖，校验请求，返回 JSON 或 SSE |
| `application/` | `SalesService` 协调重放、回答与事务。`ToolSession` 管理本轮查课、选择和留资状态 |
| `domain/` | 定义会话与课程值对象、脱敏规则和 `Catalog`、`FaqSearch`、`ConversationRepository`、`SalesLeadRepository` 端口 |
| `infrastructure/` | 适配公开课程、FAQ、SQLAlchemy 和演示表 |
| [主站前端](../../frontend/) | 小聪助手展示课程选项和详情 |

模型提示、工具次数、课程引导文案、历史截断上限、就业口径和演示人工号码在 `assistant-policy.json`。可用 `SALES_SUPPORT_PHONE` 覆盖人工号码。完整历史仍写入 `conversation_message`。模型决策和答复共用最近 `history_turns` 轮脱敏问答，默认五轮。每条正文和随附的编号名称摘要分别受 `history_message_chars` 限制。网页刷新或点击「新会话」生成新的会话 ID。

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

完整演示使用码帮主的公开课程和演示销售名单。在仓库根目录执行以下命令。

```sh
conda activate assistant
export PYTHONDONTWRITEBYTECODE=1
export DATABASE_URL=sqlite:///./contexts/sales_assistant/sales-demo.db
export SALES_FAQ_MODE=markdown
python -m contexts.sales_assistant.infrastructure.init_demo
python -m contexts.sales_assistant.infrastructure.sync_catalog
uvicorn api.main:app --host 127.0.0.1 --port 8000
```

另开终端，在仓库根目录启动主站前端。

```sh
python3 -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

打开[码聪学](http://127.0.0.1:5173)，从右下角打开「小聪助手」并点击「想学编程」，选择「后端开发」和「Java基础」。也可直接问「C++ 有哪些课」「每章作业详解有多少分钟」或发送课程 ID `1473766052560158722`。选择具体课程后可追问「每天看 30 分钟需要几天」。

发送演示手机号 `13800008123`，再开新会话选择其他课程后发送同一手机号，可核对主线索与两次意向。主站使用 JSON 接口，重试沿用原消息 ID。JSON 和 SSE 共用同一份回执。

## 接口与存储

`POST /api/v1/sales/chat` 由平台路由聚合器挂载。保留 v1.4 的请求字段和统一响应信封。前端用 `Accept: text/event-stream` 选择 SSE，`meta`、`delta`、`done` 和 `error` 使用共享封装。增量的内容来自已提交答复，`done.data` 提供完整表格和回执。

按 [售前接口契约](../../docs/api-contract.md) 使用可选 `clientMessageId` 重试。同一窗口、同一消息 ID 且请求内容相同会返回原回执，内容变化返回 409。`selection` 含 `tableId` 和 `itemId`。服务端按访客、会话和消息 ID 取回 `ConversationMessage.meta` 中的表格，再核对行 ID。课程选择按原始 ID 复查，选项过期时提示刷新。响应包含 `table`、`faqSources`、`handoffAvailable`、`handoffRecorded`。

**SQLite 演示专用，正式迁移由组长确认。** `infrastructure/demo_tables.py` 使用独立元数据，提供会话归属、幂等键、联系方式唯一键、留资明细、销售名单、轮询游标、当前负责人和跟进历史。`interface/routes.py` 在开发环境启动时复用 `init_demo.py` 的建表函数。手动运行 `init_demo.py` 可以补充两位演示销售，已有销售记录会保留。留资、派单、会话双方消息和可重放回执在一个 SQLite 事务中提交，只有提交成功才发送「已登记」。正式迁移需由组长确认建表、旧联系方式回填、唯一约束、角色装配及 MySQL 并发验证。

访客要求转人工时，应用记录意向，保留最近五个未解决的脱敏 FAQ 原问题并提供配置的电话。检索故障会提示重试或转人工。销售后台用例和 VIP 对接为保留方案，未接入接口。

仅当模型决定登记且本轮联系方式明确时，才在事务中提交线索。多个不同手机号、多个微信号、示例及可识别的第三方信息均跳过登记。模型调用中断时，已查到的课程可用模板展示，已通过校验的留资可继续提交。没有登记决定或回复格式校验失败时不会补办登记。

## 直接查课与分类浏览

默认用共享 `HttpClient` 匿名请求码帮主。配置 `MBZ_PUBLIC_CATALOG_ENABLED=false` 可关闭码帮主实时访问。站点默认读取 `MBZ_BASE_URL`，显式填写的 `COURSE_API_BASE_URL` 优先。为兼容已有代理，当该值指向非码帮主地址时，使用原 `GET /getAllSubject` 和 `GET /getFrontCourseList` 协议。完全离线演示时同时留空 `COURSE_API_BASE_URL`，先完成一次公开课程同步。

| 用户意图 | 查询方式 |
| --- | --- |
| 按 ID 查、点课程、追问已选课时 | `GET /eduservice/coursefront/getFrontCourseInfo/{id}`，校验 `data.courseWebVo.id`，只读取公开课程字段 |
| 按课名、关键词查或列出全部 | 分页读取公开列表，优先匹配规范化完整标题，再查字面子串。多个候选按字符串 ID 保存，允许同名 |
| 浏览分类 | `GET /eduservice/subject/getAllSubject` 获取实际一级和二级分类。按分类列课时传入 `subjectParentId` 和 `subjectId` |

自然语言查课时，助手从最近的分类缓存或本地目录生成本轮分类提示。用户明确点名唯一二级分类时，查课工具会复核当前目录中的父子分类 ID，再按分类列课。课程标题可以与分类名不同。同名分类需结合父方向区分，具体课名和课程 ID 仍支持直接查询。

模型用 `list_courses` 的 `scope` 表达浏览范围。继续浏览当前有效选择用 `current`，在同一方向换分类用 `direction`，明确要求列出全站公开课才用 `all`。重新选一级方向用 `catalog`。点名上级会清除原来的下级和课程。

序号按实际展示的表格快照解析，再按 ID 复核目录归属和课程。遇到已确认的空分类，本轮回执注明查询的分类，下一轮回到父方向，保留同一方向的原表编号。新列表出现后，序号对应新表。未显示过的列表不能凭当前目录顺序猜编号。上游异常且没有可用缓存，或快照有课程 ID 但本地缺少对应课程时，提示稍后同步。

选中或查到单门课时直接介绍课程，时长只在已知时展示。公开接口未提供简介时，仅从已缓存的公开列表或最新同步批次中补充同 ID、同标题的简介。仍缺少资料时如实说明。聊天气泡的简介长度由 `course_guide.intro_chars` 控制，追问具体问题仍可使用完整简介。

二级分类只查到一门课时，先说明分类名称和课程数量，再介绍课程。从多门候选中选定一门时只介绍所选课程。

分类列表的邀请不占用单课邀请。每门课在同一会话中只邀请一次，用户拒绝或已登记后停止邀请。仅拒绝留资时简短确认，提供配置的顾问电话供访客自行联系，保留当前选课。若同时提出问题，继续回答该问题。邀请和提供电话都不会创建线索或自动登记转人工。

点名和课时查询独立于分类，换课后清除不相关的旧方向、岗位和候选表，保留拒绝留资状态。按标题查不到课程时可引导留资，已拒绝留资时跳过邀约。

分类与完整公开列表使用进程内缓存，生存时间由 `MBZ_PUBLIC_CATALOG_CACHE_MINUTES` 控制，设为 0 时停用。详情明确返回 404 或空课程后，缓存有效期内抑制该 ID 的旧结果。失败时按 `COURSE_API_TIMEOUT` 和 `COURSE_API_RETRIES` 有限重试，随后提示「课程信息稍后同步」。优先复用已校验的公开列表，缺失时读取 `course.synced_at` 最新的完整非空同步批次。只有分类浏览离线或降级时使用 `data/course_tree.json` 的真实分类与课程 ID 顺序。无可用缓存时说明暂时无法核实。

## 公开课程同步

`sync_catalog` 向码帮主发送 `POST /eduservice/coursefront/getFrontCourseList/{page}/100/undefined`，请求体为 `{}`。脚本检查 `success`、`code` 和 `data` 中的分页字段，从 `data.items` 读取课程。全部分页获取成功且去重后课程数与 `total` 一致时，才在一个事务内按字符串主键更新 `course` 表。同步失败时，售前继续读取已有缓存。目标库由 `DATABASE_URL` 指定，使用已有 `course` 表。

| 课程接口 | 项目数据库 | 处理方式 |
| --- | --- | --- |
| `id` | `course_id` | 保留原始字符串 |
| `title`、`cover` | `title`、`cover_url` | 保存课程标题与封面地址 |
| `description` | `description` | 将 HTML 转成纯文本供咨询展示 |
| `duration` | `duration_minutes` | 秒换算为整数分钟，`null` 保留为空 |
| `paixu` | `sort_order` | 沿用平台排序值 |
| `subjectParentId`、`subjectId` | 仅用于实时分类筛选与响应核对 | 共享缓存缺少原始分类 ID 列。同步保留既有 `direction`、`job` 字段，查询忽略这两列 |

`lessonNum` 是课时数。时长只取 `duration`，缺失时显示待确认。登录、会员信息和已购列表属于账号接口，公开课同步仅使用课程列表。同步不删除其他业务引用的历史课程，不会更新访客、会话或线索。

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
node --test frontend/api.test.mjs
```

根目录 `pyproject.toml` 已将本目录列入 pytest 收集范围。售前测试复用 `tests/conftest.py` 的隔离夹具，使用临时 SQLite、模型替身与模拟 HTTP 响应。覆盖跨分类查课、同名选择、过期快照、降级、未解决问题、重放、留资并发、事务失败、销售轮询、跟进重开和权限。
