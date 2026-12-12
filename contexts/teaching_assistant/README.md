# teaching_assistant · 智能助教

课程答疑上下文。契约见 `docs/api-contract.md` §2，需求依据 §7.3（基于课件 RAG 检索、溯源定位、会话落库）。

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

学员身份走 body/query 的 `studentId`，落库时写入 `conversation_message.user_id`；
所有查询都带 `userId == studentId`，越权访问等价于「会话不存在」（40400）。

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

`chapterId` 由文件名序号推导（`01-python-basics.md` → `ch_py_1`），新增课件保持 `NN-xxx.md` 命名即可。
当前 3 份课件切出 **15 个块**（每章 5 节各一块）。

## 回答策略

1. 检索结果为空 → **不调 LLM**，返回固定文案「暂时无法回答，建议看视频或转人工」，`sources: []`；
2. 有命中 → 先按绝对阈值 `teaching_score_threshold`（0.5）过滤，再按**相对下限**
   `teaching_relative_score_floor`（默认 0.84）去掉与最佳命中差距过大的结果——
   BGE-M3 对中文短文本的底噪偏高，只用绝对阈值时「依据 5 处」会混进 3~4 处不相干章节；
   两个阈值都在 `Settings` 里，换语料改配置即可，不必改代码；
3. 把保留下来的切片原文连同 `headingPath` 一起塞进 prompt，要求「只依据资料回答」；
4. 追问时额外带两样东西：检索词并上上一轮问题（仅限显式指代/短追问），
   prompt 里带最近 3 轮对话且标注「上文只用于理解指代」；
5. LLM 抛错或返回空 → `LLMUnavailableError`（503 / 50001），**不落库**，避免半条会话留在历史里。

## 内部试用页面（非契约）

`GET /api/v1/teaching/ui` 是一个单文件 HTML（`interface/web/index.html`），
给组内同学在浏览器里直接对话用，**不进 OpenAPI、不参与契约**，前端接完后可整个删掉。

- 地址：`http://127.0.0.1:8000/api/v1/teaching/ui?sid=stu_1`
- `sid` 是学员 ID（缺省 `stu_1`），不同学员的历史互相隔离；
- 会话标题取「第一句提问」：列表接口只返回最后一条消息，所以页面会按需再拉一次详情补标题；
- 依赖同源接口，没有引入任何 CDN，断网也能打开。

## 测试

```bash
python -m pytest tests/teaching_assistant -q
python -m pytest -q
```

覆盖：切块规则（含代码围栏）、用例（命中/兜底/LLM 失败/参数校验）、仓储（聚合/分页/归属隔离/删除）、
接口（四个端点的响应形状与错误码）、检索适配器（metadata 映射）。

## 已知限制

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
- **相对下限默认 0.84 是这份语料实测出来的**：数值在 `Settings.teaching_relative_score_floor`，
  换课件或换 embedding 模型只改配置、不改代码，但**必须重新测分界**，否则会误杀或放噪音。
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
  会话表没有独立主键、多轮/阈值这些限制照旧见上。
