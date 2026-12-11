"""答疑用例：检索课件 → 生成回答 → 落库两条消息。

职责边界（对应 `docs/api-contract.md` §2）：
- 命中为空时**不调模型**，直接返回固定文案，避免模型在无依据时编造；
- 命中时把切片原文交给模型，要求只依据资料回答；
- 无论命中与否，user / assistant 两条消息都落库，assistant 带溯源数组。
"""

import logging
from datetime import timedelta

from shared.common.exception import BadRequestError, LLMUnavailableError, NotFoundError
from shared.common.util.date_util import utcnow
from shared.common.util.id_util import new_id
from shared.common.util.time_util import to_api_time
from shared.infrastructure.llm.port import LLMPort

from ..domain.models import (
    FALLBACK_ANSWER,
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

_ANSWER_TEMPLATE = """{history}课程资料（按相关度排序）：
{contexts}

问题：{question}

回答要求：
1. 只依据上面的资料，不要引入资料以外的知识，不要推测；
2. 第一句先给结论，再分点说明；
3. 不要复述全部资料，只讲与问题相关的部分；
4. 判定标准看「资料里有没有问题问的对象」，不看能不能给出结论：
   - 资料里出现了问题提到的对象（如问列表和元组，资料就讲了它们）→ **必须正常作答**，
     即使资料不足以得出结论，也要说明「资料没有 X，只说明了 Y」；
   - 资料里根本没出现该对象（如问微积分，资料全是 Python）→ 第一行只输出 NO_CONTENT。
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

# 短追问的结尾语气词：「优势呢」「有什么区别吗」这类省略了主语的问法。
_FOLLOW_UP_TAILS = ("呢", "吗", "吧")
_FOLLOW_UP_MAX_CHARS = 8

# 模型判定「资料完全答不了」时输出的机器标记（prompt 里指定，便于程序判定）。
# 为什么不用「课程资料里没有相关内容」这类措辞匹配：模型经常在一句话里说
# 「没有比较速度的资料」但同时又用上了资料，措辞匹配会把这种情况的依据误清空。
NO_CONTENT_MARKER = "NO_CONTENT"

# 同一问题内的相对下限：低于最高分 84% 的命中视为「顺带被检索出来的噪音」。
# 为什么需要它：BGE-M3 对中文短文本的相似度底噪偏高，只靠绝对阈值 0.5，
# 「依据 5 处」里会混进 3~4 处不相干章节，溯源反而不可信。
# 0.84 来自实测（15 个切片、10 个问题）：无关章节最高 0.832（问「变量要声明类型吗」
# 命中 OOP 章节），真正相关的邻节最低 0.853（问「列表和元组区别」命中列表节），
# 取这段分界的中点。换语料或换 embedding 模型必须重新校准。
RELATIVE_SCORE_FLOOR = 0.84


def _build_contexts(hits: list[RetrievedChunk]) -> str:
    blocks = [
        f"[{index}] 出处：{hit.chunk.heading_path}\n{hit.chunk.text}"
        for index, hit in enumerate(hits, 1)
    ]
    return "\n\n".join(blocks)


def _drop_low_confidence(hits: list[RetrievedChunk]) -> list[RetrievedChunk]:
    """去掉与最佳命中差距过大的结果（绝对阈值之上再做一次相对筛选）。"""
    if not hits:
        return hits
    best = hits[0].score
    if best <= 0:
        # 假向量/负相似度场景下相对比例没有意义，原样返回
        return hits
    floor = best * RELATIVE_SCORE_FLOOR
    return [hit for hit in hits if hit.score >= floor]


def _needs_context(question: str) -> bool:
    """判断这句话是否要靠上一轮话题才检索得到。

    只认两种**显式**信号：
    1. 出现指代词（它 / 这个 / 上述 / 前者……）；
    2. 以「呢 / 吗 / 吧」结尾且不超过 8 个字的短追问（如「优势呢」）。
    """
    text = question.strip()
    # 「其他 / 其它」里的「它」不是指代，先剔掉再判，否则「它和其他语言的区别」会被误判成追问。
    probe = text.replace("其他", "").replace("其它", "")
    if any(word in probe for word in _PRONOUNS):
        return True
    core = text.rstrip("？?。！!～~ ")
    return (
        len(core) <= _FOLLOW_UP_MAX_CHARS
        and bool(core)
        and core.endswith(_FOLLOW_UP_TAILS)
    )


def _declares_no_content(answer: str) -> bool:
    """模型是否明确判定「资料完全答不了」。

    为什么要判这个：向量检索对「形似而无关」的问题（问微积分，命中「推导式与生成器」0.54）
    没有分辨力，分数与真相关问题（0.56~0.72）几乎重叠，靠阈值切不干净。
    如果照旧挂上「依据 3 处」，前端就会出现「正文说没有、依据列 3 条」的自相矛盾。
    """
    return answer.strip().upper().startswith(NO_CONTENT_MARKER)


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
        top_k: int = 5,
        score_threshold: float = 0.5,
    ) -> None:
        self._retriever = retriever
        self._repository = repository
        self._llm = llm
        self._top_k = top_k
        self._score_threshold = score_threshold

    # ---- 提问 ----
    def ask(
        self,
        *,
        student_id: str,
        question: str,
        conversation_id: str | None = None,
    ) -> dict[str, object]:
        text = (question or "").strip()
        if not text:
            # 路由层已用 pydantic 拦一次，这里是给内部调用方的兜底
            raise BadRequestError("问题不能为空")

        requested = (conversation_id or "").strip()
        conversation = requested or new_id("conv")
        # 新会话不需要查历史（查了也一定是空），少一次数据库往返
        history = self._load_history(requested, student_id)
        prev_question = next(
            (item.message for item in reversed(history) if item.role == "user"), ""
        )

        # 检索词：追问时把上一轮问题并进来，否则「它俩哪个更快」这种句子没有主题词，
        # 向量检索无从下手；并进来之后主题词由上一轮提供，当前问句负责限定角度。
        query = f"{prev_question} {text}" if prev_question and _needs_context(text) else text
        hits = self._retriever.search(
            query, top_k=self._top_k, score_threshold=self._score_threshold
        )
        if not hits and query != text:
            # 借上文没借到，退回原问题：宁可答「没有相关内容」，也不把上一轮的话题硬塞给它。
            hits = self._retriever.search(
                text, top_k=self._top_k, score_threshold=self._score_threshold
            )
        hits = _drop_low_confidence(hits)

        if hits:
            sources = [SourceRef.from_chunk(hit).to_dict() for hit in hits]
            answer = self._generate(text, hits, history)
            if _declares_no_content(answer):
                # 模型判定资料完全答不了 → 检索到的切片就是噪音，退回契约固定文案
                sources = []
                answer = FALLBACK_ANSWER
        else:
            sources = []
            answer = FALLBACK_ANSWER

        self._save(conversation, student_id, text, answer, sources)
        return {"conversationId": conversation, "answer": answer, "sources": sources}

    def _load_history(self, conversation_id: str, student_id: str) -> list[MessageRecord]:
        """取最近几轮消息（时间正序）。新会话没有历史，返回空列表。"""
        if not conversation_id:
            return []
        return self._repository.list_recent(
            conversation_id, student_id, limit=HISTORY_TURNS * 2
        )

    def _generate(
        self, question: str, hits: list[RetrievedChunk], history: list[MessageRecord]
    ) -> str:
        prompt = _ANSWER_TEMPLATE.format(
            history=_render_history(history),
            contexts=_build_contexts(hits),
            question=question,
        )
        try:
            # 温度 0：答疑要的是同一问题同一答案，0.2 会让「能不能答」的判定在两次调用间摇摆
            result = self._llm.chat(prompt, system=_SYSTEM_PROMPT, temperature=0.0)
        except Exception as exc:  # noqa: BLE001 - 上游实现各异，统一转 503
            logger.exception("teaching llm call failed", extra={"question": question[:50]})
            raise LLMUnavailableError("智能助教暂时不可用，请稍后重试或转人工") from exc

        answer = (result.content or "").strip()
        if not answer:
            raise LLMUnavailableError("智能助教暂时不可用，请稍后重试或转人工")
        return answer

    def _save(
        self,
        conversation_id: str,
        student_id: str,
        question: str,
        answer: str,
        sources: list[dict[str, object]],
    ) -> None:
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
                    sources=sources,
                ),
            ]
        )

    # ---- 历史 ----
    def list_conversations(
        self, *, student_id: str, page: int, page_size: int
    ) -> dict[str, object]:
        result: ConversationPage = self._repository.list_conversations(
            student_id, page=page, page_size=page_size
        )
        return {
            "items": [
                {
                    "conversationId": item.conversation_id,
                    "lastMessage": item.last_message,
                    "messageCount": item.message_count,
                    "updatedAt": to_api_time(item.updated_at),
                }
                for item in result.items
            ],
            "total": result.total,
            "page": result.page,
            "pageSize": result.page_size,
        }

    def get_conversation(
        self, *, conversation_id: str, student_id: str, page: int, page_size: int
    ) -> dict[str, object]:
        messages, total = self._repository.list_messages(
            conversation_id, student_id, page=page, page_size=page_size
        )
        if total == 0:
            raise NotFoundError("会话不存在或无权访问")

        return {
            "items": [
                {
                    "messageId": item.message_id,
                    "role": item.role,
                    "message": item.message,
                    "sources": item.sources,
                    "createTime": to_api_time(item.create_time),
                }
                for item in messages
            ],
            "total": total,
            "page": page,
            "pageSize": page_size,
        }

    def delete_conversation(
        self, *, conversation_id: str, student_id: str
    ) -> dict[str, object]:
        deleted = self._repository.delete_conversation(conversation_id, student_id)
        if not deleted:
            raise NotFoundError("会话不存在或无权访问")
        return {"conversationId": conversation_id, "deleted": True}
