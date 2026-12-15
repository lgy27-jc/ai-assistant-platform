# teaching_assistant · 智能助教

课程答疑上下文。契约见 `docs/api-contract.md` §2，需求依据 §7.3（基于课件 RAG 检索、溯源定位、会话落库）。

## 快速启动

```bash
uvicorn api.main:app --reload
```

启动后打开 `http://127.0.0.1:8000/api/v1/teaching/ui`，会自动跳到答疑页
（`/api/v1/teaching/preview/#center/teaching`）。只起这一个进程即可，不需要另外起前端静态服务。
首次提问前要等模型预热（页面会提示「正在准备课件…」）。

## 职责

| 做 | 不做 |
|---|---|
| 课件切块、向量化入库 | 出题（`exam_paper_generation`） |
| 按问题检索课件片段 | 批改（`exam_grading`） |
| 调 LLM 基于片段生成回答 | 售前话术（`sales_assistant`） |
| 会话与消息落库、分页、删除 | 学情统计（`learning_analytics`） |

## 分层

```
domain/          chunking（切块规则）、models（切片/溯源/消息）、ports（两个 Protocol）
application/     qa_service（检索 → 生成 → 落库 → 历史）
infrastructure/  retriever（Milvus）、conversation_repository（SQLAlchemy）、ingest（入库脚本）
interface/       schemas（请求/响应）、dependencies（装配）、routes（四个端点）
```

依赖方向：`interface → application → domain`，`infrastructure` 实现 `domain/ports.py` 的端口。
`domain` 只依赖标准库，因此切块规则可以脱离数据库和向量库单测。

**对外字段名只出现在 `interface/`**：应用服务返回领域对象（`AnswerResult` / `ConversationPage` /
`MessageRecord`，snake_case，时间还是 `datetime`），由 `interface/routes.py` 翻译成
`schemas` 里的 camelCase 响应模型并统一格式化成 `+08:00`。契约改字段时只需要动这一处；
application 里出现 `conversationId` 这类名字就是分层串了。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/v1/teaching/ask` | 提问，返回 `answer` + `sources` |
| GET | `/api/v1/teaching/conversations?studentId=&page=&pageSize=` | 会话列表 |
| GET | `/api/v1/teaching/conversations/{id}?studentId=` | 会话消息 |
| DELETE | `/api/v1/teaching/conversations/{id}?studentId=` | 删除会话 |

学员身份以登录 token 为准（`shared.infrastructure.auth.dependencies` 的
`get_identity` + `resolve_student_id`，与练习、学情同一份实现）：匿名 → 401/40100；
body/query 里的 `studentId` 已改为可选，传了必须与 token 一致，否则 403/40300。
落库时把 token 里的真实 id 写入 `conversation_message.user_id`，所有查询都带
`userId == studentId`，跨学员访问等价于「会话不存在」（40400）。

## 课件入库

```bash
python -m contexts.teaching_assistant.infrastructure.ingest --check   # 只切块统计
python -m contexts.teaching_assistant.infrastructure.ingest           # 全量重建向量库
```

- 切块规则：按二级标题切节，**块首行是出处标题**（`章 > 节`），单块 ≤ 800 字，换块带 50 字重叠；
- 标题必须进正文：实测去掉标题行后，问「魔术方法有哪些」命中的是「推导式与生成器」，
  问「生成器是什么」命中的是「集合」——短问题靠的就是标题这几个字；
- metadata：`{chapterId, chapterTitle, headingPath}`，检索命中后原样回填 `sources`；
- 集合名带维度后缀（`teaching_assistant_chunks_d1024`），切换 embedding 不会混库；
- 入库是**先删后建**：向量库没有「按来源批量删」的高层 API，文档变短时旧尾巴会变幽灵切片。

`chapterId` 由「课程前缀 + 文件名序号」推导（`agent/01-LangGraph.md` → `ch_agent_1`），新增课件保持 `NN-xxx.md` 命名即可。

### 一门课一个集合

目录约定：`data/docs/*.md` 是 Python 基础，`data/docs/<课程>/*.md` 是其余课程。
新增一门课只要建目录、放 md，**不用改代码**（`infrastructure/catalog.py` 会按目录名派生前缀与集合名）。

| 课程 | 目录 | 集合基名 | 章号前缀 | 块数 |
|---|---|---|---|---|
| Python 基础 | `data/docs/` | `teaching_assistant_chunks` | `ch_py_N` | 15 |
| 大模型 Agent | `agent/` | `..._agent` | `ch_agent_N` | 336 |
| RAG 与向量检索 | `rag/` | `..._rag` | `ch_rag_N` | 262 |
| 深度学习 | `dl/` | `..._dl` | `ch_dl_N` | 172 |
| Web（Vue / MVC） | `web/` | `..._web` | `ch_web_N` | 63 |
| Git | `git/` | `..._git` | `ch_git_N` | 78 |
| 运维与部署 | `ops/` | `..._ops` | `ch_ops_N` | 131 |

合计 27 份资料、**1057 块**。Python 的集合名故意不带后缀——它最早入库，本地向量库、
演示脚本和试用页地址都在用这个名字，改名要连带清库。

**为什么要拆**：不同课程会撞同一批词。实测 Redis 那份与 Python「集合 set」章节的相似度
**0.740**，SQL 的 `CASE WHEN` 与「流程控制」0.668，PyTorch 的 `__init__` 与「魔术方法」0.630——
同库时学生问「集合怎么去重」，top1 会落到 Redis。拆开以后每门课只在自己范围内比，
合并时再按分数排序，跨课干扰只剩「分数可比」这一条。

**拆完的实测（32 个问题，阈值放到 0.1 看完整分布）**：29 个「本课程有答案」的问题里，
top1 落在本课程 **25 个**；「集合怎么去重」的 top1 从 Redis（0.740）变成 Python 集合 set（0.636），
Redis 的 set/Zset 章节降到第 2、3 位（0.604 / 0.589）。跨课的 4 个是：私有属性（Python 0.525 输给
dify 自定义工具 0.526，几乎打平）、前端装依赖（输给 MCP 的「安装依赖」）、`__init__`、`CASE WHEN`
（后两个语料里本来就没讲）。

**串课被压住了，但没有消失**：0.604 仍在相对下限内（0.636 × 0.84 = 0.534），
所以 Redis 的切片还会作为「依据」出现在 `sources` 里。要彻底分开得靠 rerank 或按课程路由，
两者都要动公共层或引入新依赖，当前不做——判定交给 prompt 的「只依据资料回答 + 无依据说没有」。

### 24 份 PDF 怎么进来的

补充资料是 PDF，`ingest` 只认 Markdown，所以先离线转 md 再入库：

- 保留**文字层里的知识点**（章节编号 → `##` 层级，碎裂的硬换行合并成段落）；
- **截图里的内容不入库**：PDF 里 emoji 常被抽成未配对代理字符（`\ud83d` 这种半个字符），
  分词器遇到会直接抛 `TypeError`，转换时必须清洗掉 `U+D800–U+DFFF`；
- 密度最低的 5 份（大模型通识 269 字/页、Git 第1部分 292、Redis 319、服务器购买 342、
  Git 第2部分 351）是「正文 + 大量截图」的课件，文字层是连续句子，所以照常入库，
  但**截图里讲的内容它答不了**；
- PDF 原件不进仓库（71MB），只提交转换后的 md。


## 回答策略

1. 检索**查所有课程集合**（`catalog.collection_bases`）：每个集合各取 `top_k`，
   合并、按正文去重，然后按分数降序截断到 `top_k`——每门课都能提供候选，不会「问别的课就只会答 Python」。
   **但截断不是纯按分数**：主课最高分比次课高 6% 以上时，主课保底 `ceil(top_k*0.6)`=3 个名额，
   防止「答案对、依据 5 处里 4 处是别的课」。主课不明确时（如「集合怎么去重」只领先 5.5%）
   完全走原逻辑，因为主课判错时给配额会把错的那门课放大。实测 22 题只影响 1 题，
   定值与代价见 `infrastructure/retriever.py` 的 `PRIMARY_COURSE_MARGIN`；
2. 检索结果为空 → **不调 LLM**，返回固定文案「暂时无法回答，建议看视频或转人工」，`sources: []`；
3. 有命中 → 先按绝对阈值 `teaching_score_threshold`（**0.48**，768 模型重扫的结果；
   m3 时代是 0.5）过滤，再按**相对下限** `teaching_relative_score_floor`（0.84）
   去掉与最佳命中差距过大的结果。这个相对下限在 768 上**已经不起区分作用**——
   同课程第二依据最低 0.788，跨课程噪音最高就是 top1（1.000），两个分布重叠，
   换任何值都只能"砍一条噪音换一条真依据"。留着是为了切回 m3 时仍按原分界工作，
   详细实测见 README 末节与 `qa_service.py` 注释。两个阈值都在 `Settings` 里，
   换语料改配置即可，不必改代码；
4. 把保留下来的切片原文连同 `headingPath` 一起塞进 prompt，要求「只依据资料回答」；
5. 追问时额外带两样东西：检索词并上上一轮问题（仅限显式指代/短追问），
   prompt 里带最近 3 轮对话且标注「上文只用于理解指代」；
6. LLM 抛错或返回空 → `LLMUnavailableError`（503 / 50001），**不落库**，避免半条会话留在历史里。

## 内部试用页面（非契约）

`GET /api/v1/teaching/ui` 是入口，**不进 OpenAPI、不参与契约**，前端接完后可整个删掉。
它实际做两件事：返回一个几十字节的跳转页（顺手把预热排到后台），然后跳到
`/api/v1/teaching/preview/` —— 那里由后端**同源托管**平台前端（`frontend/`，免构建的静态 SPA）。

- 地址：`http://127.0.0.1:8000/api/v1/teaching/ui`
- **模型预热时机可配**：`.env` 里 `TEACHING_WARMUP_ON_STARTUP=false`（默认，看接口/测试不吃内存）时，
  预热在进入助教页查询预热状态、或提交首问时触发；改成 `true` 则服务启动即在后台预热
  （`api/main.py` 的 lifespan 调 `start_warm_up()`，非阻塞线程、失败不影响启动），
  用户进入页面可直接提问，不再等「正在准备课件…」；
- 只需要后端一个进程：**不用**另起 `python -m http.server`，也不用 5173 端口；
- 跳转用相对路径，不写死端口。换了 `--port` 页面自动跟到新端口，
  前端 `config.js` 的 `site.origin` 就是真实端口，接口不会连到旧端口去；
- `sid` 参数**已不生效**（旧链接不报错而已）：学员身份以登录令牌为准（`resolve_student_id` 只认 token，
  `config.js` 的 `studentId` 默认空、不提供演示假学员）。要换人测试得退出后重新登录，
  详见 `interface/web/README.md` §4；
- 会话标题取「第一句提问」：会话列表接口直接返回每个会话的首条 user 消息，
  页面不需要再拉详情补标题；
- 静态资源（样式、脚本、字体、图标）全部同源、无 CDN，断网也能打开页面；
  但课程库数据来自外部（`www.mbz-edu.cn`），断网时那部分会显示为空，不影响提问；
- 地址由哪三处决定、换端口或改路由前缀要动哪里、接口清单与实测耗时，见
  [`interface/web/README.md`](interface/web/README.md)（给前端同学的接入说明）。

## 测试

```bash
python -m pytest tests/teaching_assistant -q
python -m pytest -q
```

覆盖：切块规则（含代码围栏）、课程目录（集合名/章号前缀/只查有课的目录）、用例（命中/兜底/LLM 失败/参数校验）、
仓储（聚合/分页/归属隔离/删除）、接口（四个端点的响应形状与错误码）、检索适配器（metadata 映射、跨集合合并去重截断、课程配额）、
评测脚本的判分与基线对比。

### 改检索前后的固定动作

```bash
# 仓库里已经有一份基线（contexts/teaching_assistant/tools/baseline.json），
# 换模型/换语料/改阈值之后要重存：
python -m contexts.teaching_assistant.tools.eval_retrieval \
    --save-baseline contexts/teaching_assistant/tools/baseline.json

# 改完再跑，退化会以退出码 1 结束
python -m contexts.teaching_assistant.tools.eval_retrieval \
    --baseline contexts/teaching_assistant/tools/baseline.json
```

40 题固定题库（A 类 30 / B 类 6 / C 类 4），输出 top1 命中率、top_k 内召回、跨课噪音、兜底数。
**它只测检索，不测答案对错**——答案有没有编造仍然只能按 `TEST-QUESTIONS.md` 人工验收。
题库改了要同步改 `TEST-QUESTIONS.md`（`--check-doc` 会查漏），不然两边会各说各话。

三个符号的含义（不看会误读报告）：

| 符号 | 含义 | 计入命中率吗 |
|---|---|---|
| ✅ / ⚠️ / ❌ | top1 命中 / top_k 内但排名靠后 / 完全没召回 | 计 |
| 🧷 | 已人工复核过根因的失败（`Case.known_issue`），报告里单列 | 不计，也不计入退化 |
| — | 歧义题或 C 类（库里没有），检索层无权判对错 | 不计 |

**兜底题（`expect=fallback`）单独成组**：它们比的是「该空有没有空」，不是排名。
放进计分分母等于塞一道永远拿不到 top1 分的死题（会把命中率系统性压低 2 个点），
它的命中也不能算成「跨课噪音」（没有期望课程，噪音无定义）。

当前已知问题 1 条：**B5「缓存怎么用」该兜底却命中 5 条**，内容是 ops 课 Redis 的安装配置
（sysctl / 拷 redis.conf / 多线程参数），没有一条讲缓存用法。已复核为真实缺陷、非标注过时，
修法要动切块层，暂缓；记录在 `Case.known_issue` 里，避免下次被当成新退化。

## 需求追踪

接口字段以 `docs/api-contract.md` §2 为准。需求文档（码帮智 v1.0）只写到功能级，**§15.1 没有给助教接口路径**，
下表是功能条目到实现的对应关系，验收时按此核对。

| 需求 | 要求 | 实现位置 | 用例 |
|---|---|---|---|
| FR-008 | 基于课件/视频 RAG 回答，溯源到课件位置 | `qa_service.ask` → `retriever.search`，响应 `sources` 4 字段 | `test_hit_generates_answer_with_sources`、`test_ask_returns_answer_and_sources` |
| FR-009 | 每次答疑落两条消息（role 区分），assistant 带 sources | `_save` 写 user/assistant 各一条，`sources` 存 JSON 列 | `test_saves_user_then_assistant_messages` |
| FR-009 | `conversationId` 前端生成、按学员标识归属 | 前端值优先，未传时 `new_id("conv")` 兜底；`owner_of` 校验归属 | `test_keeps_given_conversation_id`、`test_unknown_conversation_id_is_treated_as_new_session` |
| §9.3 / §11.2 | 无依据不编造，明确提示 | prompt 约定 `NO_CONTENT` → 清空 sources + 固定文案 | `test_sources_cleared_when_model_says_no_content`、`test_no_hit_returns_fixed_fallback_without_calling_llm` |
| §11.1 | LLM 失败「尝试备用方案（重试一次）」 | `_generate` 重试一次，仍失败 503 且不落库 | `test_llm_failure_is_retried_once_then_succeeds`、`test_llm_failure_raises_503_and_saves_nothing` |
| §12.1 / §12.2 | 不得跨学员读写 | 归属校验 404/40400，不检索、不写消息 | `test_foreign_conversation_id_is_rejected_without_writing`、`test_history_is_isolated_by_student` |
| ACC-005 | 能基于课件回答并定位到课件位置 | `sources` 给 `chapterId/chapterTitle/headingPath`，定位到章节而非页码 | 同上 |
| §11.2 补充 | 「我有哪些课程 / 我的成绩」这类**学员个人数据**问题不能瞎答 | `_is_personal_data_question` → 不检索不调模型，回 `PERSONAL_DATA_ANSWER` 指到「我的课程 / 学情」页 | `test_personal_data_question_skips_retrieval_and_llm`、`test_knowledge_question_with_personal_pronoun_still_retrieves` |

**需求与实现不一致、已按契约执行的三处**：

- `sources` 存在 `ConversationMessage` 上，但需求 §14.2.7 字段表没列这一列（FR-009 明确要求 assistant 带溯源）。
  以 FR-009 和契约为准，字段表缺行。
- 越权 `conversationId` 返回 404/40400：需求只写「以学员 id 标识归属」，没写越权行为；契约 §2 补了规则，按契约执行。
- 模型失败不降级：契约未定义助教的失败响应，维持 503 并重试一次。

## 已知限制

- **个人数据类问题靠问法匹配，覆盖不了所有说法**：`_is_personal_data_question` 只认
  「我/我们 + 有/买/报/选 + 课程」「我的进度/成绩/订单」「我什么时候考试」这几类固定搭配。
  「我那两门课讲得咋样」这种绕开的问法仍会走检索，可能又照着 `courses = [...]` 的示例答。
  不做「含我字就拦」是故意的：技术答疑里「我觉得」「我的代码报错了」很常见，
  误伤会把能答的问题也拦成兜底。**这是取舍，不是遗漏**：漏判回到旧行为，误判会让功能变差。
- **会话表没有独立主键**：一个会话的消息靠 `conversation_id` 聚合，没有 `conversation` 表，
  因此无法记录标题、创建时间等会话级字段；要支持「重命名会话」需先补表（找组长）。
- **多轮上下文靠「显式信号」触发**：只有出现指代词（它 / 这个 / 上述 / 前者）或以
  「呢 / 吗 / 吧」结尾的短追问（「优势呢」）时，才把上一轮问题并进检索词；
  模型侧固定带最近 3 轮（单条截 300 字），并明确告诉它「上文只用于理解指代，不能当知识依据」。
  没有用「句子短 = 追问」的启发式：「微积分怎么求导」同样很短，但它是新话题。
  边界：省略主语又不用语气词的问法（如「优缺点」）仍会被当成新问题。
- **检索是纯向量**：没有关键词召回，专有名词写错一个字就可能低于阈值（「装饰器」在课件里
  确实没讲，所以返回兜底是对的；但「装试器」这种错字会被判成没讲）。
- **「有没有依据」由模型判定，不是分数判定**：prompt 要求资料完全无关时输出 `NO_CONTENT`，
  应用层据此退回固定文案并清空 `sources`。原因：无关问题的分数（0.50~0.54）与相关问题
  （0.56~0.72）几乎重叠，靠阈值切不干净（问微积分会命中「推导式与生成器」0.54）。
  代价：判定依赖模型，**同一个追问在连续重复提问时可能先给部分回答、后转兜底**
  （上文里已有「资料没写」的结论，模型会顺着它下判断）。生成温度已设为 0 以降低抖动。
  **这组分数是只有 Python 一份课件时测的**。加进 6 门课以后重测：29 个本课程问题的最低 top1 是
  0.477（「CASE WHEN 怎么写」，语料里确实没讲 SQL 语法），课外问题的最高 top1 是 0.540
  （「微积分怎么求导」命中推导式章节）——**两类仍然重叠**，所以「有没有依据」必须
  继续由模型判定，单靠阈值切不干净。
- **多集合检索 = 多次查询向量化**：`search_similar` 只接受文本，每调一次就重新算一遍 query 向量
  （实测 183ms/次，7 门课约 1.3s/问）。正确做法是「算一次向量、在多个集合上复用」，但公共层没有
  接受向量的入口；自己调底层 `search` 又得重写 `_ensure_loaded` 的 load 逻辑——那正是之前删掉的
  workaround。所以**按公共接口逐个查，代价记账**：这是要提给组长的公共层改进
  （`search_similar` 增加 `query_vector` 可选入参）。
- **相对下限 0.84 已按 768 重扫，结论是保持不动**：40 题实测下相关与无关的相对分
  **完全重叠**（同课程第 2 条最低 0.788、P10 0.874；跨课程噪音中位 0.88、最高就是 top1），
  任何取值都只能"砍一条噪音换砍一条真依据"。所以这个参数在 768 上已经不起区分作用，
  留着是为了切回 m3 时仍按原分界（0.832/0.853）工作。**真正能压噪音的是绝对阈值和
  top_k，不是它。**
- **`conversationId` 的归属单独校验**（契约 §2）：`ask` 收到非空 `conversationId` 时先查归属，
  属于别人 → 404/40400，且不检索、不调模型、不写消息；不存在才按新会话处理。
  端口方法 `owner_of` **故意不带 `student_id` 过滤**——带过滤会把「会话不存在」和
  「会话属于别人」压成同一个结果，而这正是 A 的消息被写进 B 会话的成因。
- **删除是硬删**：`DELETE` 直接删消息行，没有软删除与回收站。删完后该 `conversationId`
  即视为「不存在」，任何学员再用它提问都会被当作新会话并占用这个 ID（契约未禁止，属预期行为）。
- **集合 load 归 shared，本模块不再自己 load**：`shared.vectorstore.search_similar` 内部
  `_ensure_loaded` 会在集合存在时先 `load_collection`，并按 `(milvus_uri, collection)` 进程内只 load 一次。
  本模块曾经在 `infrastructure/retriever.py` 里自己补过一份 workaround，公共层修好后已删除——
  两处都 load 只会多一次 RPC，还会让「谁负责 load」这件事没有唯一答案。
