# 售前咨询 Agent

从游客咨询到课程推荐、留资和派单。浏览器入口是[码聪学主站的小聪助手](../../frontend/README.md)。

## 咨询流程

服务先核对会话归属和消息回执，再按需初始化模型。点击、表格纯序号、唯一匹配的选项名称、当前分级名称和独立的长数字课程 ID 由后端直接校验。自然语言提问由 DeepSeek 结合本轮脱敏问题、同一访客在此会话的近期问答、当时展示的编号和当前选择来判断意图。工具能查询课程、计算课时、检索 FAQ、登记意向和提供顾问联系渠道。

| 代码位置 | 职责 |
| --- | --- |
| `interface/` | 组装共享依赖，校验请求，返回 JSON 或 SSE |
| `application/` | `SalesService` 协调重放、回答与事务。`ToolSession` 管理本轮查课、选择和留资状态 |
| `domain/` | 定义会话与课程值对象、脱敏规则和 `Catalog`、`FaqSearch`、`ConversationRepository`、`SalesLeadRepository` 端口 |
| `infrastructure/` | 适配公开课程、FAQ、SQLAlchemy 和售前业务表 |
| [主站前端](../../frontend/) | 小聪助手展示课程选项和详情 |

模型提示、工具次数、课程引导文案、历史截断上限见 `assistant-policy.json`。顾问电话由 `support_phone` 统一配置，点击「联系顾问」即可查看，无需先填写个人信息。就业等政策以检索到的 FAQ 为准。模型决策和答复共用最近 `history_turns` 轮脱敏问答，默认五轮。每条正文和随附的编号名称摘要分别受 `history_message_chars` 限制。服务端把每次成功咨询的双方消息写入 `conversation_message`，来源为 `sales`。

点击窗口外侧或右上角关闭按钮都会结束本轮会话，清空草稿并中止页面接收旧回复。再次打开时使用新的会话 ID。点击小聪、最小化按钮或按 Esc 收起时，保留会话和草稿。关闭课程详情或留资表单不会结束会话。界面显示可重试的提示和可用的追踪 ID。

## 本地运行

在仓库根目录启动后端。使用项目的 Python 3.10 `assistant` 环境，并按仓库 README 配置 DeepSeek。

项目在开发和部署环境中均使用 SQLite。服务启动时会创建缺失的售前表，并为旧的留资明细表补充可空的 `remark` 列，保留原记录。只测试聊天时，在仓库根目录运行以下命令，数据会保存到售前目录。

```sh
DATABASE_URL=sqlite:///./contexts/sales_assistant/sales-demo.db \
SALES_FAQ_MODE=markdown PYTHONDONTWRITEBYTECODE=1 \
python -m uvicorn api.main:app --reload
```

展开 `POST /api/v1/sales/chat`，点击 **Try it out**，执行请求体中预填的「首次打招呼」示例。[Swagger](http://127.0.0.1:8000/docs)

本地联调使用码帮主的公开课程。在仓库根目录执行以下命令。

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

打开[码聪学](http://127.0.0.1:5173)，从右下角打开「小聪助手」并输入「想学编程」，选择「后端开发」和「Java基础」。也可直接问「C++ 有哪些课」「每章作业详解有多少分钟」或发送课程 ID `1473766052560158722`。选择具体课程后可追问「每天看 30 分钟需要几天」。

选定二级分类后，课程列表会显示缩略封面、课名、时长和简介。点击课程可查看完整介绍，关闭详情不会发送消息。点击右侧或详情内的「选择这门课」会发送意向课程。也可回复序号或课名。即使分类下只有一门课，也会先展示候选，等待访客选择。

点击「填写联系方式」打开表单。姓名必填，备注选填，联系电话与微信号至少填一项，两项都填时分别校验。取消不会发送消息，提交成功后聊天只显示「我刚刚提交了联系方式！」和登记结果。再开新会话用同一联系方式提交，可以核对主线索和每次独立的意向明细。

## 接口与存储

`POST /api/v1/sales/chat` 支持 JSON 和 SSE。主站默认请求 SSE。用 [JSON 模式](http://127.0.0.1:5173/?salesTransport=json#home) 可验证同一套交互。SSE 先发 `meta`，普通问答按分句检查并发送正文 `delta`。工具决策和模型 JSON 保留在服务端。涉及留资、顾问电话及固定回复时，服务端在事务提交后分段发送。最终 `done.data` 包含完整回答、表格和回执。出错发 `error`，客户端丢弃本轮预览，重试时沿用原消息编号。

按[售前接口契约](../../docs/api-contract.md)使用 `clientMessageId`。同一窗口、同一消息 ID 且内容相同会返回原回执，内容变化返回 409。断网后结果未知时重试沿用原 ID。收到明确的可重试回执后再次查询使用新 ID，触发新的检索。

| 字段 | 页面处理 |
| --- | --- |
| `table`、`courses` | 按原表行号、唯一名称或按钮选课。按钮传回 `selection.tableId` 和 `selection.itemId`，后端核对访客、会话、表格快照和实时课程 ID |
| `continueTableId` | 空分类没有新表时，允许回到上一张同方向的表格换选 |
| `canLeaveContact`、`leadCaptured` | 允许邀请时展示「填写联系方式」按钮，事务提交成功后才确认登记 |
| `handoffAvailable`、`handoffRecorded` | 可点击「联系顾问」按钮。客户端发送「我要联系顾问」，服务端记录咨询意向并提供可用的联系渠道。点击本身不会创建线索、拨号或发起回拨 |
| `faqSources`、`retryable` | FAQ 来源及版本保留在接口和会话记录中，售前窗口不展示。临时故障时提供重试 |

### 留资请求

表单继续使用聊天接口。`message` 固定为「提交联系方式」，`leadForm` 与 `selection` 分开提交。每次主动提交使用新的 `clientMessageId`。传输中断时用原 ID 和原表单重试，同一 ID 改填内容会返回 409。输入校验失败可在原表单中修改。

| `leadForm` 字段 | 校验和处理 |
| --- | --- |
| `name` | 姓名必填，最多 64 个字符 |
| `phone` | 联系电话沿用 11 位大陆手机号规则，可带 86 或 +86 前缀、空格和短横线 |
| `wechat` | 微信号以英文字母开头，6–20 位，可含英文字母、数字、下划线和短横线 |
| `remark` | 备注选填，最多 2000 个字符。入库前隐藏其中的联系方式和已填写的姓名 |

表单不进入大模型、对话消息或回执正文。服务端读取当前会话选定的方向、二级分类和课程 ID，忽略客户端的方向与分类提示。只查看列表时保留分类意向，明确选课后才记录课程。未提供表单的旧客户端仍可通过自然语言留资。

### 线索与销售名单

首次留资归入唯一的销售组，按可接单顺序轮流派给销售。没有可接单人员时保留待分配线索。下列命令在目标 SQLite 已有项目公共表时追加销售，请将环境变量设为实际员工 ID 和姓名。重复执行保留已有员工及其状态。

```sh
python -m contexts.sales_assistant.infrastructure.init_demo --rep "$SALES_REP_ID" "$SALES_REP_NAME"
```

初始化命令不带参数时只建表。派单只使用已录入的正式员工，旧版保留账号不参与分配。相同手机号跨会话归档到同一主线索，仅留微信则按微信归档。手机号和微信命中不同线索时保留手机号对应线索并记下冲突。每次独立提交保留咨询方向、二级分类、课程和脱敏备注。主线索保留最近一次有效备注。已结束的线索重新留资后恢复待跟进，原负责人已停用时待分配。

模型无法响应时，仍支持已核验的表格选项、FAQ、课时计算结果和明确的留资请求。访客可以紧接着上一条邀请直接回复联系方式。换话题后，旧邀请不会触发自动登记。示例、第三方或多个不同的同类联系方式不登记。留资、派单、会话消息和回执共用一个 SQLite 事务。人工咨询只记录意向和最近五个尚未解决的脱敏问题。销售后台界面联调仍为保留方案，未接入接口。

## 直接查课与分类浏览

默认用共享 `HttpClient` 匿名请求码帮主。配置 `MBZ_PUBLIC_CATALOG_ENABLED=false` 可关闭码帮主实时访问。站点默认读取 `MBZ_BASE_URL`，显式填写的 `COURSE_API_BASE_URL` 优先。为兼容已有代理，当该值指向非码帮主地址时，使用原 `GET /getAllSubject` 和 `GET /getFrontCourseList` 协议。使用本地课程快照时同时留空 `COURSE_API_BASE_URL`，先完成一次公开课程同步。

| 用户意图 | 查询方式 |
| --- | --- |
| 按 ID 查、点课程、追问已选课时 | `GET /eduservice/coursefront/getFrontCourseInfo/{id}`，校验 `data.courseWebVo.id`，只读取公开课程字段 |
| 按课名、关键词查或列出全部 | 分页读取公开列表，优先匹配规范化完整标题，再查字面子串。多个候选按字符串 ID 保存，允许同名 |
| 浏览分类 | `GET /eduservice/subject/getAllSubject` 获取实际一级和二级分类。按分类列课时传入 `subjectParentId` 和 `subjectId` |

自然语言查课时，助手从最近的分类缓存或本地目录生成本轮分类提示。用户明确点名唯一二级分类时，查课工具会复核当前目录中的父子分类 ID，再按分类列课。课程标题可以与分类名不同。同名分类需结合父方向区分，具体课名和课程 ID 仍支持直接查询。

模型用 `list_courses` 的 `scope` 表达浏览范围。继续浏览当前有效选择用 `current`，在同一方向换分类用 `direction`，明确要求列出全站公开课才用 `all`。重新选一级方向用 `catalog`。点名上级会清除原来的下级和课程。

序号按实际展示的表格快照解析，再按 ID 复核目录归属和课程。遇到已确认的空分类，本轮回执注明查询的分类并提供联系顾问和留资入口。浏览位置回到父方向，保留同一方向的原表编号。`emptyInterest` 单独保存二级意向，只用于留资归属。泛问「还有哪些课程」继续展示同方向的二级分类。换选岗位、方向或直查其他课程时清除旧意向。新列表出现后，序号对应新表。未显示过的列表不能凭当前目录顺序猜编号。上游异常且没有可用缓存，或快照有课程 ID 但本地缺少对应课程时，提示稍后同步。

查到多门课程时，小聪说明课程总数，引导访客查看下方的课程资料。单门课程介绍只使用已核实的课名和核心内容，模型摘录的原句必须能在简介中核对。封面、简介和时长在课程表或详情中查看。明确追问课时时按真实分钟数回答。公开接口未提供简介时，仅从已缓存的公开列表或最新同步批次中补充同 ID、同标题的简介。仍缺少资料时如实说明。聊天气泡的简介长度由 `course_guide.intro_chars` 控制，追问具体问题仍可使用完整简介。

二级分类只查到一门课时，也会生成带课程 ID 的选项表。子课程名称完整显示，长标题自动换行。简介预览最多显示 36 个字符，超出部分用「······」标记。详情窗口使用该次返回的完整资料。选课时服务端按原始课程 ID 复核。

访客明确二级分类后开始邀请。分类列表的邀请不占用单课邀请。每门课在同一会话中只邀请一次，用户拒绝或已登记后停止邀请。仅拒绝留资时简短确认并保留当前选课。若同时提出问题，继续回答该问题。邀请和展示号码都不会自动创建线索或发起转接。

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

售前服务优先读取进程环境变量 `SALES_FAQ_MODE`，其次读取项目根目录的 `.env`。未设置时，`dev`、`local`、`test` 默认按关键词查询 `data/faq.md`，其他环境默认使用稠密检索。Compose 模板显式传入的默认值为 `markdown`。启用 `dense` 后，即使索引不可用也不会改读未发布的 FAQ 文件。

报名、就业与学习问题优先从 FAQ 查证。查无依据会明确说明并提供联系顾问入口。检索异常自动重试一次，仍失败则保留原问题，提示稍后重试。切换至稠密检索前，在与运行时相同的 `MILVUS_URI`、向量模型和阈值下离线构建候选集合。使用 Milvus Lite 时需让构建进程独占该库。

```sh
python -m contexts.sales_assistant.infrastructure.build_faq --candidate sales_faq_v1
```

确认报名、试听、包就业、自学和零基础选课五类查询均通过后，将部署环境中的 `SALES_FAQ_MODE` 设为 `dense`，并将 `FAQ_COLLECTION` 设为 `sales_faq_v1`，重启后端。使用 Compose 时更新部署目录的 `.env` 并重建后端容器。构建失败不改当前集合，回滚时恢复原配置。项目开发环境默认使用 BGE-M3，部署模板使用小型中文模型，不能直接混用两者的索引。

`infrastructure/hybrid.py` 中 BM25、RRF 和本地精排均为保留方案，未接入接口。

```sh
python -m pytest -p no:cacheprovider contexts/sales_assistant/tests
ruff check --no-cache contexts/sales_assistant
lint-imports --no-cache
node --test frontend/*.test.mjs
```

根目录 `pyproject.toml` 已将本目录列入 pytest 收集范围。售前测试复用 `tests/conftest.py` 的隔离夹具，使用临时 SQLite、模型替身与模拟 HTTP 响应。覆盖跨分类查课、同名选择、过期快照、降级、未解决问题、重放、留资并发、事务失败、销售轮询、跟进重开和权限。
