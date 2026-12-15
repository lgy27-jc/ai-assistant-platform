"""答疑用例：检索课件 → 生成回答 → 落库两条消息。

职责边界（对应 `docs/api-contract.md` §2）：
- 命中为空时**不调模型**，直接返回固定文案，避免模型在无依据时编造；
- 命中时把切片原文交给模型，要求只依据资料回答；
- 学员个人数据类问题（我有哪些课程 / 我的进度成绩）**不检索也不调模型**：
  助教没有账号数据通道，检索只会命中课件里的示例数组（见 `_is_personal_data_question`）；
- 无论命中与否，user / assistant 两条消息都落库，assistant 带溯源数组。
"""

import logging
import re
from collections.abc import Generator
from datetime import timedelta

from shared.common.exception import BadRequestError, LLMUnavailableError, NotFoundError
from shared.common.util.date_util import utcnow
from shared.common.util.id_util import new_id
from shared.common.util.reply import final_reply
from shared.infrastructure.llm.port import LLMPort

from ..domain.models import (
    FALLBACK_ANSWER,
    PERSONAL_DATA_ANSWER,
    AnswerResult,
    ConversationPage,
    MessageRecord,
    RetrievedChunk,
    SourceRef,
)
from ..domain.ports import ChunkRetrieverPort, ConversationRepositoryPort

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "你是课程答疑助教。只能依据用户提供的课程资料回答，"
    "不要引入资料以外的知识，不要编造例子、数字或结论。"
)

# 历史段的位置在**资料之后**，这是实测结论不是审美：12-14 用 768 跑同一问题、
# 同一份资料，只改历史位置——放最前面输出 NO_CONTENT（判成跑题），挪到资料后面
# 正常作答。原因是资料里相关的那条常排第 4，前面是跨课程噪音，历史排在开头会把
# 模型注意力锚到上一轮话题；放到后面时它先读资料，历史只用来解析指代。
_ANSWER_TEMPLATE = """课程资料（按相关度排序）：
{contexts}

问题：{question}

{history}回答要求：
1. 只依据上面的资料，不要引入资料以外的知识，不要推测；
2. 第一句先给结论，再分点说明；
3. 不要复述全部资料，只讲与问题相关的部分；
4. 判定标准看「资料里有没有问题问的对象」，不看能不能给出结论：
   - 资料里出现了问题提到的对象（如问列表和元组，资料就讲了它们）→ **必须正常作答**，
     即使资料不足以得出结论，也要说明「资料没有 X，只说明了 Y」；
   - 资料里根本没出现该对象（如问微积分，资料全是 Python）→ 第一行只输出 NO_CONTENT；
5. 仅在「第 4 条判定为必须作答」的前提下才用本条：资料里的代码、示例输出、
   「模拟 / 演示 / 测试」性质的固定文本是在举例，**不是事实** —— 可以引用来解释知识点，
   但不能当成真实信息回答，尤其是日期、分数、姓名、数量这类取值。此时直接说明
   「资料里只有示例数据，不是真实答案」，再说资料能证明什么，**不许把示例值当成结论开头**。
   本条不放宽第 4 条：资料里根本没有问题问的对象时，仍然只输出 NO_CONTENT。
6. 对话上文只用来解析指代，不是让你复述。问题里出现「它 / 这个 / 前者」时，
   先把它还原成**上一轮问题**里提到的那个对象，再回答**这一句**问的内容；
   上文已经答过的部分不要重讲。
"""

_HISTORY_TEMPLATE = """对话上文（只用来判断「它 / 这个 / 前者」指的是什么，**不能当作知识依据**）：
{lines}

"""

# 送进 prompt 的历史轮数（1 轮 = 1 问 + 1 答）。3 轮足够理解指代，再多只是白烧 token。
HISTORY_TURNS = 3
# 历史单条截断长度：模型只需要知道「上一轮在聊什么」，不需要复读整段回答。
HISTORY_MESSAGE_CHARS = 300

# 显式指代词。只认这些，不做「句子短就是追问」的长度启发式——
# 「微积分怎么求导」同样很短，但它是独立的新话题，借上文会把上一轮的知识点硬塞给它。
_PRONOUNS = ("它", "他", "她", "这个", "那个", "这些", "那些", "上述", "前者", "后者", "这俩", "那俩")

# 可以安全删掉的指代词（用于追问时补一次「去代词」检索）。
# 「他 / 她」不在里面：技术答疑里也可能真的指某个人，删掉会改变语义。
# 长的排前面，避免「这个」先被拆成「这」+「个」这类残句。
_PRONOUN_STRIPPABLE = ("这些", "那些", "这个", "那个", "上述", "前者", "后者", "这俩", "那俩", "它")

# 判断「去代词后还有没有实体」时要忽略的疑问词与语气词，见 `_has_topic`。
_TOPIC_NOISE = (
    "呢",
    "吗",
    "吧",
    "怎么",
    "怎样",
    "如何",
    "为什么",
    "为啥",
    "什么",
    "多少",
    "哪些",
    "哪个",
)

# 短追问的结尾语气词：「优势呢」「有什么区别吗」这类省略了主语的问法。
_FOLLOW_UP_TAILS = ("呢", "吗", "吧")
_FOLLOW_UP_MAX_CHARS = 8

# 整句就是个追问、自己不含任何主题词的问法。**不能靠"含「怎么 / 为什么」就借上文"**：
# 「集合怎么去重」自带对象，属独立问题，借上文会把上一轮的话题词混进检索词。
# 只有「为什么」单独成句时才真需要上一轮提供对象。
_FOLLOW_UP_EXACT = frozenset(
    {
        "为什么", "为啥", "怎么", "如何", "然后", "接着", "继续说", "详细点",
        "具体点", "举个例子", "再举个例子", "举个例", "再来一个", "再说说", "展开说说",
    }
)
# 这些开头且不超过 8 字：主题只能来自上一轮（「再举一个例子」「详细说说」）。
# 12-14 实测：「再举个例子」不被认成追问时，检索会命中「7.5 再看一个非常常见的例子」
# 并**照着广播规则作答**——比退兜底更糟，用户会以为答对了。
_FOLLOW_UP_PREFIXES = ("再举", "举个", "详细说", "具体说", "展开说", "多说", "再说")

# 序号型追问：「第 4 步是什么？」「第三条呢」。整句只有一个序号，没有任何主题词，
# 单靠这句话检索不到东西（实测三次全部走兜底）。序号不定，没法塞进 _FOLLOW_UP_EXACT，
# 只能用模式。
#
# 模式收得很窄，只认「第 + 数字 + 量词」和「刚才/上面 + 说讲提」，
# 不认「第二章讲什么」——那是自带对象的新问题，借上文会把上一轮话题硬塞进去。
_FOLLOW_UP_PATTERNS = (
    re.compile(r"第\s*[0-9一二三四五六七八九十]+\s*[步条点项个]"),
    re.compile(r"^(刚才|刚刚|上面|前面)(说|讲|提)"),
)

# 「个人数据」类问句：问的是「我买了什么课 / 我的进度成绩」，不是课件知识点。
# 助教没有学员数据端口（见 domain/ports.py），检索只会命中课件里的示例数组
# （rag/04 的 `courses = [...]`、`users = [...]`），模型照着念就会把招生项目、
# 示例学员当成用户自己的数据（12-14 实测：「我有哪些课程」答出 9 个新加坡留学项目）。
#
# 只认「我 + 固定动作/字段」的搭配，**不做「含我字就拦」**：技术答疑里
# 「我觉得这题难」「我的代码报错了」很常见，误伤会把正常知识问题也拦成兜底。
# 宁窄勿宽：漏判只是回到旧行为（走检索），误判会让能答的问题答不了。
_PERSONAL_DATA_PATTERNS = (
    # 我有哪些课程 / 我买了哪些课 / 我报了哪几门课 / 我选了什么课
    re.compile(
        r"(我|本人|我们)[^，。？！]{0,6}(有|买|购|报|选)[^，。？！]{0,4}"
        r"(哪些|什么|哪几|几门|多少)[^，。？！]{0,2}(课程|课(?!件))"
    ),
    # 我的课程有哪些 / 我的课有多少门 / 我的课程是什么
    # 只认「列举 / 数量」意图：不认「我的课有什么重点」——那是问课程内容，
    # 该走检索。「有哪些」比「有什么」明确，用它当分界。
    re.compile(
        r"(我|本人|我们)(的)?(已购|已报|已选)?(课程|课(?!件))(列表)?"
        r"[^，。？！]{0,2}(有哪些|哪几门|多少门|是什么)"
    ),
    # 我的学习进度 / 我的成绩 / 我的分数 / 学分 / 错题
    re.compile(
        r"(我|本人|我们)[^，。？！]{0,4}(的)?[^，。？！]{0,4}"
        r"(进度|成绩|分数|学分|学时|错题)"
    ),
    # 我的订单 / 学费 / 缴费 / 账号 / 手机号
    re.compile(
        r"(我|本人|我们)[^，。？！]{0,4}(的)?[^，。？！]{0,4}"
        r"(订单|账单|学费|缴费|账号|手机号)"
    ),
    # 我学到哪了 / 我还剩几节课
    re.compile(r"(我|本人)[^，。？！]{0,4}(学到哪|学到什么程度|还剩[几多少])"),
    # 我什么时候考试 / 我们哪天上课（课程安排也属账号数据，不是课件内容）
    re.compile(
        r"(我|本人|我们)[^，。？！]{0,4}(什么时候|哪天|几号)[^，。？！]{0,4}"
        r"(考试|考|上课)"
    ),
)

# 模型判定「资料完全答不了」时输出的机器标记（prompt 里指定，便于程序判定）。
# 为什么不用「课程资料里没有相关内容」这类措辞匹配：模型经常在一句话里说
# 「没有比较速度的资料」但同时又用上了资料，措辞匹配会把这种情况的依据误清空。
NO_CONTENT_MARKER = "NO_CONTENT"

# 相对下限的**数值**已移到 `Settings.teaching_relative_score_floor`，由装配层注入
# （换语料/换模型时改配置即可，不必改代码）。下面保留「为什么需要它」以及两次
# 定值依据，因为重新校准时唯一有用的就是这些实测口径。
# BGE-M3（1024）时代：中文短文本相似度底噪偏高，只靠绝对阈值 0.5，「依据 5 处」
# 里会混进 3~4 处不相干章节，溯源反而不可信。0.84 来自实测（15 个切片、10 个问题）：
# 无关章节最高 0.832（问「变量要声明类型吗」命中 OOP 章节），真正相关的邻节
# 最低 0.853（问「列表和元组区别」命中列表节），取这段分界的中点。
# bge-base-zh（768，现默认）重扫（40 题、绝对阈值 0.48、top5 候选）：
# 这条分界**不存在了**——同课程第 2 条依据的 rel 最低 0.788、P10 0.874、中位 0.958，
# 而跨课程噪音 rel 中位 0.88、最高的直接坐在 top1（如「RAG 的链路」被 agent 抢第一）。
# 两个分布重叠，任何取值都只能"砍一条噪音换砍一条真依据"（0.70→0.84 实测：真依据
# -14、噪音 -13）。所以数值留在 0.84：768 上它不是最优，是无解时的原位；
# 切回 m3 时原始分界仍然成立，同一份配置要服务两档模型。


def _build_contexts(hits: list[RetrievedChunk]) -> str:
    blocks = [
        f"[{index}] 出处：{hit.chunk.heading_path}\n{hit.chunk.text}"
        for index, hit in enumerate(hits, 1)
    ]
    return "\n\n".join(blocks)


def _drop_low_confidence(
    hits: list[RetrievedChunk], floor_ratio: float
) -> list[RetrievedChunk]:
    """去掉与最佳命中差距过大的结果（绝对阈值之上再做一次相对筛选）。"""
    if not hits:
        return hits
    best = hits[0].score
    if best <= 0:
        # 假向量/负相似度场景下相对比例没有意义，原样返回
        return hits
    floor = best * floor_ratio
    return [hit for hit in hits if hit.score >= floor]


def _strip_pronouns(text: str) -> str:
    """去掉指代词，留下这句话里「自己带对象」的部分。

    实测依据（D2：「它和封装有什么区别？」）：
    - 原句直接检索 → **0 条**（「它」把句子稀释成没有主题）；
    - 拼上上一轮「什么是多态？」→ 2 条，全是多态的切片，封装一条都进不来；
    - 去掉「它」→「封装有什么区别」→ 命中「面向对象编程 > 2. 封装」。

    所以追问时除了带上文检索，还要用这一段单独检索一次，否则当前问句里
    新出现的概念会被上一轮话题整段压掉，模型只能答「资料中未出现 X」。
    """
    stripped = text
    for word in _PRONOUN_STRIPPABLE:
        stripped = stripped.replace(word, "")
    # 句首常剩「和 / 与 / 那」这类连接词，带着它们检索会多引入无关语义
    return stripped.strip(" 　？?。！!，,、和与")


def _has_topic(text: str) -> bool:
    """去掉疑问词和语气词之后，这句话还剩下实体吗。

    用来决定「去代词单独检索」值不值得做：「怎么用」「呢」这类去干净之后什么都不剩，
    单查只会带回无关切片；「封装有什么区别」剩下「封装有区别」，值得查。
    """
    rest = text
    for word in _TOPIC_NOISE:
        rest = rest.replace(word, "")
    return len(rest.strip(" 　？?。！!，,、和与")) >= 2


def _merge_hits(
    primary: list[RetrievedChunk], extra: list[RetrievedChunk], top_k: int
) -> list[RetrievedChunk]:
    """合并两次检索的结果，按分数降序去重后截断。

    不做「primary 优先占位」：当前问句的弱命中会把上文提供的强对象挤出去，
    而这里两次检索各自代表的正是「新概念」和「上文对象」，两边都得留位。
    """
    seen: set[tuple[str, str]] = set()
    merged: list[RetrievedChunk] = []
    for hit in sorted([*primary, *extra], key=lambda item: item.score, reverse=True):
        key = (hit.chunk.heading_path, hit.chunk.text)
        if key in seen:
            continue
        seen.add(key)
        merged.append(hit)
        if len(merged) >= top_k:
            break
    return merged


def _needs_context(question: str) -> bool:
    """判断这句话是否要靠上一轮话题才检索得到。

    只认三种**显式**信号：
    1. 出现指代词（它 / 这个 / 上述 / 前者……）；
    2. 以「呢 / 吗 / 吧」结尾且不超过 8 个字的短追问（如「优势呢」）；
    3. 序号型追问（「第 4 步是什么」「刚才说的那个」）。
    """
    text = question.strip()
    # 「其他 / 其它」里的「它」不是指代，先剔掉再判，否则「它和其他语言的区别」会被误判成追问。
    probe = text.replace("其他", "").replace("其它", "")
    if any(word in probe for word in _PRONOUNS):
        return True
    core = text.rstrip("？?。！!～~ ")
    if not core:
        return False
    if core in _FOLLOW_UP_EXACT:
        return True
    if any(pattern.search(core) for pattern in _FOLLOW_UP_PATTERNS):
        return True
    if len(core) <= _FOLLOW_UP_MAX_CHARS and core.startswith(_FOLLOW_UP_PREFIXES):
        return True
    return len(core) <= _FOLLOW_UP_MAX_CHARS and core.endswith(_FOLLOW_UP_TAILS)


def _is_personal_data_question(question: str) -> bool:
    """这句话问的是不是「学员自己的账号数据」。

    命中就不检索、不调模型，直接回 `PERSONAL_DATA_ANSWER`：
    这类问题课件里没有答案，检索却总能命中（课件里有招生项目、示例学员、
    `courses = [...]` 这类种子数据），交给模型只会把示例念成用户的事实。

    边界：只覆盖 `_PERSONAL_DATA_PATTERNS` 里的固定问法。「我那两门课讲得咋样」
    这种绕开的问法仍会走检索——宁可漏判（回到旧行为），也不扩大规则去误伤
    「我的代码报错了」这类真该答的问题。
    """
    text = question.strip()
    return any(pattern.search(text) for pattern in _PERSONAL_DATA_PATTERNS)


def _declares_no_content(answer: str) -> bool:
    """模型是否明确判定「资料完全答不了」。

    为什么要判这个：向量检索对「形似而无关」的问题（问微积分，命中「推导式与生成器」0.54）
    没有分辨力，分数与真相关问题（0.56~0.72）几乎重叠，靠阈值切不干净。
    如果照旧挂上「依据 3 处」，前端就会出现「正文说没有、依据列 3 条」的自相矛盾。
    """
    return answer.strip().upper().startswith(NO_CONTENT_MARKER)


def _require_student_id(student_id: str) -> str:
    """校验并归一化学员身份。

    路由层用 `min_length=1` 拦过一次，但挡不住 `"   "`：空白 ID 会一路查到
    「查无数据」，前端看到的是「没有会话」而不是「参数错了」，比直接 400 更难排查。
    契约 §0.2 要求 `studentId` 必填，这里对四个入口统一兜底。
    """
    value = (student_id or "").strip()
    if not value:
        raise BadRequestError("studentId 不能为空")
    return value


def _render_history(records: list[MessageRecord]) -> str:
    """把历史消息压成 prompt 里的一段文字；没有历史时返回空串。"""
    if not records:
        return ""
    lines = []
    for record in records:
        speaker = "学员" if record.role == "user" else "助教"
        message = (record.message or "").strip().replace("\n", " ")
        if len(message) > HISTORY_MESSAGE_CHARS:
            message = message[:HISTORY_MESSAGE_CHARS] + "…"
        lines.append(f"{speaker}：{message}")
    return _HISTORY_TEMPLATE.format(lines="\n".join(lines))


class TeachingQaService:
    """智能助教的应用服务。

    构造参数全部是端口或纯配置，因此单测可以注入内存实现，不碰数据库与向量库。
    """

    def __init__(
        self,
        *,
        retriever: ChunkRetrieverPort,
        repository: ConversationRepositoryPort,
        llm: LLMPort,
        relative_score_floor: float,
        top_k: int = 5,
        score_threshold: float = 0.5,
    ) -> None:
        self._retriever = retriever
        self._repository = repository
        self._llm = llm
        # 故意不给默认值：`Settings.teaching_relative_score_floor` 已经有默认 0.84，
        # 这里再来一个就成了两个默认值——别人改配置却没传参时，行为与配置不一致，
        # 而且这种错极难发现。宁可测试构造多写一个参数。
        self._relative_score_floor = relative_score_floor
        self._top_k = top_k
        self._score_threshold = score_threshold

    # ---- 提问 ----
    def ask(
        self,
        *,
        student_id: str,
        question: str,
        conversation_id: str | None = None,
    ) -> AnswerResult:
        return final_reply(
            self.ask_stream(
                student_id=student_id,
                question=question,
                conversation_id=conversation_id,
                stream=False,
            )
        )

    def ask_stream(
        self,
        *,
        student_id: str,
        question: str,
        conversation_id: str | None = None,
        stream: bool = True,
    ) -> Generator[str, None, AnswerResult]:
        """先同步校验，确保会话归属错误仍在发送流式响应头之前返回。"""
        student_id = _require_student_id(student_id)
        text = (question or "").strip()
        if not text:
            # 路由层已用 pydantic 拦一次，这里是给内部调用方的兜底
            raise BadRequestError("问题不能为空")

        requested = (conversation_id or "").strip()
        conversation = requested or new_id("conv")
        if requested:
            # 契约 §2：`conversationId` 由前端生成，只作分组键，归属必须单独校验。
            # 已存在但属于别人 → 404/40400，且**不检索、不调模型、不写消息**。
            # 不校验的后果不是「答错」，是 A 的消息被写进 B 的会话：
            # 之后按会话查询、教师端查看、导出都会串数据。
            # 报 404 而不是 403，是为了不泄露「这个会话 ID 存在」。
            owner = self._repository.owner_of(requested)
            if owner is not None and owner != student_id:
                raise NotFoundError("会话不存在或无权访问")
        return self._answer(student_id, text, requested, conversation, stream)

    def _answer(
        self, student_id: str, text: str, requested: str, conversation: str, stream: bool
    ) -> Generator[str, None, AnswerResult]:
        # 新会话不需要查历史（查了也一定是空），少一次数据库往返
        history = self._load_history(requested, student_id)
        prev_question = next(
            (item.message for item in reversed(history) if item.role == "user"), ""
        )

        # 个人数据类问题在这里就结束：不检索、不调模型。
        # 位置在归属校验之后，是为了保住契约的 404 语义——拿别人的 conversationId
        # 问「我有哪些课程」仍然是 404，不能因为这句话不需要检索就放行落库。
        # 落库照旧（FR-009 每次答疑两条消息），只看课件也答不了的这句话仍要留在历史里。
        if _is_personal_data_question(text):
            self._save(conversation, student_id, text, PERSONAL_DATA_ANSWER, [])
            return AnswerResult(
                conversation_id=conversation,
                answer=PERSONAL_DATA_ANSWER,
                sources=[],
            )

        # 检索词：追问时既要用上文补出「它」指代的对象，也要让当前这句里的新概念
        # 单独占位——只拼成一条会把新概念压掉，见 `_search` 的实测记录。
        follow_up = _needs_context(text)
        hits = self._search(prev_question, text, follow_up)
        hits = _drop_low_confidence(hits, self._relative_score_floor)

        sources: list[SourceRef] = []
        if hits:
            # 历史总是带着——干扰已经靠"放在资料之后"解决（见 `_ANSWER_TEMPLATE`）。
            # 试过更省事的「不是追问就不带」，NO_CONTENT 确实没了，但「再举个例子」
            # 这类漏判的短追问会直接照着跑偏的检索结果编答案，比兜底更危险。
            answer = yield from self._generate(text, hits, history, stream)
            if _declares_no_content(answer):
                # 模型判定资料完全答不了 → 检索到的切片就是噪音，退回契约固定文案
                answer = FALLBACK_ANSWER
            else:
                sources = [SourceRef.from_chunk(hit) for hit in hits]
        else:
            answer = FALLBACK_ANSWER

        self._save(conversation, student_id, text, answer, sources)
        return AnswerResult(conversation_id=conversation, answer=answer, sources=sources)

    def _search(self, prev_question: str, text: str, follow_up: bool) -> list[RetrievedChunk]:
        """追问时取两次检索的并集，其余情况就是一次普通检索。

        为什么必须是两次（12-14 实测，768 模型 / 阈值 0.48 / top5）：
        - 只查「当前问句」：「它和封装有什么区别」→ **0 条命中**，
          「它」把句子稀释成没有主题；
        - 只查「上文 + 当前问句」→ 2 条，全是多态的切片，**封装一条都进不来**，
          模型于是答「资料中未出现封装」；
        - 去掉「它」后单独查「封装有什么区别」→ 命中「面向对象编程 > 2. 封装」。
        所以带上文的那次负责给「它」找对象，去代词的那次负责给新概念占位。
        """
        if not (prev_question and follow_up):
            return self._retriever.search(
                text, top_k=self._top_k, score_threshold=self._score_threshold
            )

        contextual = self._retriever.search(
            f"{prev_question} {text}",
            top_k=self._top_k,
            score_threshold=self._score_threshold,
        )
        focused_text = _strip_pronouns(text)
        if focused_text != text and _has_topic(focused_text):
            focused = self._retriever.search(
                focused_text, top_k=self._top_k, score_threshold=self._score_threshold
            )
            hits = _merge_hits(contextual, focused, self._top_k)
        else:
            hits = contextual
        if hits:
            return hits
        # 借上文没借到，退回原问题：宁可答「没有相关内容」，也不把上一轮的话题硬塞给它。
        return self._retriever.search(
            text, top_k=self._top_k, score_threshold=self._score_threshold
        )

    def _load_history(self, conversation_id: str, student_id: str) -> list[MessageRecord]:
        """取最近几轮消息（时间正序）。新会话没有历史，返回空列表。"""
        if not conversation_id:
            return []
        return self._repository.list_recent(
            conversation_id, student_id, limit=HISTORY_TURNS * 2
        )

    def _generate(
        self, question: str, hits: list[RetrievedChunk], history: list[MessageRecord], stream: bool
    ) -> Generator[str, None, str]:
        prompt = _ANSWER_TEMPLATE.format(
            history=_render_history(history),
            contexts=_build_contexts(hits),
            question=question,
        )
        for attempt in range(2):
            emitted = False
            try:
                if stream:
                    parts = []
                    for part in self._stream_text(prompt):
                        emitted = True
                        parts.append(part)
                        yield part
                    answer = "".join(parts)
                    if not emitted:
                        # _stream_text 只在识别到机器标记时正常结束且无正文。
                        return NO_CONTENT_MARKER
                else:
                    result = self._llm.chat(prompt, system=_SYSTEM_PROMPT, temperature=0.0)
                    answer = (result.content or "").strip()
                if not answer:
                    raise ValueError("empty completion")
                return answer
            except Exception as exc:
                # 发出首段后再重试会把两次回答拼接在一起，改由客户端整条重试。
                if attempt or emitted:
                    raise LLMUnavailableError("智能助教暂时不可用，请稍后重试或转人工") from exc
                logger.warning("teaching llm call failed, retrying once: %s", type(exc).__name__)

    def _stream_text(self, prompt: str) -> Generator[str, None, None]:
        """保留可能跨片段的 NO_CONTENT 前缀和尾部空白，确保增量与入库正文一致。"""
        pending = ""
        started = False
        for chunk in self._llm.stream(prompt, system=_SYSTEM_PROMPT, temperature=0.0):
            pending += chunk
            if not started:
                pending = pending.lstrip()
                if _declares_no_content(pending):
                    return
                if NO_CONTENT_MARKER.startswith(pending.upper()):
                    continue
                started = True
            text = pending.rstrip()
            if text:
                yield text
                pending = pending[len(text) :]
        if not started:
            if not pending.strip():
                raise ValueError("empty completion")
            yield pending.rstrip()

    def _save(
        self,
        conversation_id: str,
        student_id: str,
        question: str,
        answer: str,
        sources: list[SourceRef],
    ) -> None:
        # 落库用契约形状的 JSON（`sources` 列是给接口层直接拼响应用的），
        # 序列化只在 SourceRef.to_dict 一处，避免应用层再手写一遍字段名。
        stored_sources = [ref.to_dict() for ref in sources]
        # 两条消息必须能被稳定地区分出先后：同一微秒写入时按时间排序会乱，
        # 所以 assistant 显式 +1ms（对外仍按秒格式化，看不出来）。
        base = utcnow()
        self._repository.append(
            [
                MessageRecord(
                    message_id=new_id("m"),
                    conversation_id=conversation_id,
                    student_id=student_id,
                    role="user",
                    message=question,
                    create_time=base,
                    sources=None,
                ),
                MessageRecord(
                    message_id=new_id("m"),
                    conversation_id=conversation_id,
                    student_id=student_id,
                    role="assistant",
                    message=answer,
                    create_time=base + timedelta(milliseconds=1),
                    sources=stored_sources,
                ),
            ]
        )

    # ---- 历史 ----
    def list_conversations(
        self, *, student_id: str, page: int, page_size: int
    ) -> ConversationPage:
        """返回一页会话摘要（时间仍是领域里的 datetime，格式化交给接口层）。"""
        return self._repository.list_conversations(
            _require_student_id(student_id), page=page, page_size=page_size
        )

    def get_conversation(
        self, *, conversation_id: str, student_id: str, page: int, page_size: int
    ) -> tuple[list[MessageRecord], int]:
        messages, total = self._repository.list_messages(
            conversation_id,
            _require_student_id(student_id),
            page=page,
            page_size=page_size,
        )
        if total == 0:
            raise NotFoundError("会话不存在或无权访问")
        return messages, total

    def delete_conversation(self, *, conversation_id: str, student_id: str) -> None:
        deleted = self._repository.delete_conversation(
            conversation_id, _require_student_id(student_id)
        )
        if not deleted:
            raise NotFoundError("会话不存在或无权访问")
