"""答疑用例：命中生成、未命中兜底、LLM 失败、落库两条消息。"""

from datetime import datetime

import pytest

from contexts.teaching_assistant.application import qa_service
from contexts.teaching_assistant.application.qa_service import TeachingQaService
from contexts.teaching_assistant.domain.models import (
    FALLBACK_ANSWER,
    PERSONAL_DATA_ANSWER,
    Chunk,
    ConversationPage,
    ConversationSummary,
    MessageRecord,
    RetrievedChunk,
    SourceRef,
)
from shared.common.exception import BadRequestError, LLMUnavailableError, NotFoundError
from shared.infrastructure.llm import FakeLLMAdapter


class StubRetriever:
    def __init__(self, hits: list[RetrievedChunk]) -> None:
        self._hits = hits
        self.calls: list[tuple[str, int, float]] = []

    def search(self, query: str, *, top_k: int, score_threshold: float):
        self.calls.append((query, top_k, score_threshold))
        return list(self._hits)


class StubRepository:
    def __init__(
        self,
        *,
        page: ConversationPage | None = None,
        messages: tuple[list, int] | None = None,
        deleted: int = 0,
        recent: list | None = None,
        owners: dict[str, str] | None = None,
    ) -> None:
        self.appended: list = []
        self._page = page or ConversationPage()
        self._messages = messages or ([], 0)
        self._deleted = deleted
        self._recent = recent or []
        # conversationId → 归属学员；不在表里的表示「这个会话从未被写入过」
        self._owners = owners or {}
        self.recent_calls: list[tuple[str, str, int]] = []
        self.owner_calls: list[str] = []

    def append(self, messages):
        self.appended.extend(messages)

    def list_conversations(self, student_id, *, page, page_size):
        return self._page

    def list_messages(self, conversation_id, student_id, *, page, page_size):
        return self._messages

    def list_recent(self, conversation_id, student_id, *, limit):
        self.recent_calls.append((conversation_id, student_id, limit))
        return list(self._recent)[-limit:]

    def delete_conversation(self, conversation_id, student_id):
        return self._deleted

    def owner_of(self, conversation_id):
        self.owner_calls.append(conversation_id)
        return self._owners.get(conversation_id)


def _hit(score: float = 0.82) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=Chunk(
            text="多态指同一接口在不同类型上有不同实现。",
            chapter_id="ch_py_2",
            chapter_title="面向对象编程",
            heading_path="面向对象编程 > 多态",
        ),
        score=score,
    )


def _chunk(heading: str, score: float) -> RetrievedChunk:
    """指定小节标题的命中，用来验证「新概念有没有进候选」。"""
    return RetrievedChunk(
        chunk=Chunk(
            text=f"{heading} 的正文。",
            chapter_id="ch_py_2",
            chapter_title="面向对象编程",
            heading_path=heading,
        ),
        score=score,
    )


def _service(
    retriever: StubRetriever,
    repository: StubRepository,
    llm,
    *,
    relative_score_floor: float = 0.84,
) -> TeachingQaService:
    return TeachingQaService(
        retriever=retriever,
        repository=repository,
        llm=llm,
        relative_score_floor=relative_score_floor,
        top_k=3,
        score_threshold=0.5,
    )


def test_stream_yields_before_completion_and_saves_only_the_full_answer():
    repository = StubRepository()
    consumed = []

    class Model:
        def stream(self, prompt, **kwargs):
            assert kwargs["temperature"] == 0.0
            for part in ["  同一接口\n", " 不同实现  "]:
                consumed.append(part)
                yield part

    service = _service(StubRetriever([_hit()]), repository, Model())
    reply = service.ask_stream(student_id="member", question="什么是多态？")
    assert next(reply) == "同一接口"
    assert len(consumed) == 1 and not repository.appended
    assert next(reply) == "\n 不同实现"
    assert not repository.appended
    with pytest.raises(StopIteration) as end:
        next(reply)
    result = end.value.value
    assert result.answer == "同一接口\n 不同实现"
    assert len(repository.appended) == 2
    assert repository.appended[1].message == result.answer
    assert repository.appended[1].sources == [x.to_dict() for x in result.sources]


def test_stream_retries_before_first_token_only_and_discards_interrupted_turn():
    repository = StubRepository()
    calls = []

    class Model:
        def stream(self, prompt, **kwargs):
            calls.append(prompt)
            if len(calls) == 1:
                yield " "
                return
            yield "同一接口"
            raise RuntimeError("upstream disconnected")

    service = _service(StubRetriever([_hit()]), repository, Model())
    reply = service.ask_stream(student_id="member", question="什么是多态？")
    assert next(reply) == "同一接口"
    with pytest.raises(LLMUnavailableError):
        next(reply)
    assert len(calls) == 2 and not repository.appended


def test_hit_generates_answer_with_sources():
    llm = FakeLLMAdapter(["多态指同一接口在不同类型上有不同实现，例如同一方法在子类中重写。"])
    retriever = StubRetriever([_hit()])
    repository = StubRepository()

    result = _service(retriever, repository, llm).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert result.conversation_id.startswith("conv_")
    assert result.answer.startswith("多态指同一接口")
    assert result.sources == [
        SourceRef(
            chapter_id="ch_py_2",
            chapter_title="面向对象编程",
            heading_path="面向对象编程 > 多态",
            score=0.82,
        )
    ]
    # 检索参数来自配置，不能写成魔法数字
    assert retriever.calls == [("什么是多态？", 3, 0.5)]
    # 资料必须真的进了 prompt，否则模型只能凭空说
    assert "面向对象编程 > 多态" in llm.calls[0]["prompt"]
    assert "只能依据" in llm.calls[0]["system"]


def test_prompt_forbids_treating_examples_as_facts():
    """课件里的示例/模拟数据不得当成事实。

    踩过的坑：问「期末考试什么时候」，模型拿 `04-LangGraph.md` 里 demo 的固定返回
    「教务系统：本课程考试时间为 11 月 15 日」当了真实答案。语料本身没错——那是教学
    示例，错在 prompt 没区分「举例」和「事实」。这条测试锁住该约束不被顺手删掉。
    """
    llm = FakeLLMAdapter(["资料里只有示例数据，不是真实答案。"])
    # 问句不能用「我们期末考试什么时候」：那句已按个人数据短路（不调模型），
    # 拿不到 prompt。这里换成同一段示例数据、但属于课件内容的问题。
    _service(StubRetriever([_hit()]), StubRepository(), llm).ask(
        student_id="stu_1", question="资料里的课程项目列表是示例还是真实数据？"
    )

    prompt = llm.calls[0]["prompt"]
    assert "不是事实" in prompt
    # 光说「别把示例当事实」不够，必须点名日期/分数这类最容易误导的取值
    assert "日期" in prompt


def test_saves_user_then_assistant_messages():
    llm = FakeLLMAdapter(["多态的说明。"])
    repository = StubRepository()

    _service(StubRetriever([_hit()]), repository, llm).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert [m.role for m in repository.appended] == ["user", "assistant"]
    user, assistant = repository.appended
    assert user.message == "什么是多态？"
    assert user.sources is None
    assert assistant.message == "多态的说明。"
    assert assistant.sources and assistant.sources[0]["chapterId"] == "ch_py_2"
    # 两条消息时间必须严格有序，否则历史列表里会颠倒
    assert assistant.create_time > user.create_time


def test_no_hit_returns_fixed_fallback_without_calling_llm():
    llm = FakeLLMAdapter(["不应该被调用"])
    repository = StubRepository()

    result = _service(StubRetriever([]), repository, llm).ask(
        student_id="stu_1", question="明天北京天气怎么样"
    )

    assert result.answer == FALLBACK_ANSWER
    assert result.sources == []
    assert llm.calls == []
    assert len(repository.appended) == 2


@pytest.mark.parametrize(
    "question",
    [
        "我有哪些课程",
        "我买了哪些课",
        "我的课程有哪些",
        "我的学习进度怎么样",
        "我的成绩是多少",
        "我们还剩几节课",
        "我什么时候考试",
    ],
)
def test_personal_data_question_skips_retrieval_and_llm(question):
    """个人数据类问题：不检索、不调模型、不挂依据，但两条消息照旧落库。

    2026-12-14 实测（768 / 阈值 0.48）：「我有哪些课程」会命中 rag 课
    `data/docs/rag/04-SqlLite-与-NLtoSql.md` 的 `courses = [...]`（0.5259），
    模型把 9 个新加坡招生项目当成学员自己的课答出来。助教没有账号数据端口，
    这类问题只能明确说查不到并指路。
    """
    retriever = StubRetriever([_hit()])
    repository = StubRepository()
    llm = FakeLLMAdapter(["不应该被调用"])

    result = _service(retriever, repository, llm).ask(
        student_id="stu_1", question=question
    )

    assert result.answer == PERSONAL_DATA_ANSWER
    assert result.sources == []
    assert retriever.calls == []
    assert llm.calls == []
    assert len(repository.appended) == 2


@pytest.mark.parametrize(
    "question",
    [
        "Python 里 list 和 tuple 有什么区别",
        "我的代码报错了怎么排查",
        "我的课有什么重点",
        "我觉得多态很难理解",
        "我的 Python 环境怎么配",
    ],
)
def test_knowledge_question_with_personal_pronoun_still_retrieves(question):
    """含「我」的知识问题不能被误判成个人数据——误判的代价是能答的问题答不了。"""
    retriever = StubRetriever([])

    result = _service(retriever, StubRepository(), FakeLLMAdapter()).ask(
        student_id="stu_1", question=question
    )

    assert retriever.calls, "应走检索"
    assert result.answer == FALLBACK_ANSWER


def test_foreign_conversation_id_wins_over_personal_data_short_circuit():
    """短路在归属校验之后：拿别人的会话问「我有哪些课程」仍然是 404，且不落库。"""
    repository = StubRepository(owners={"conv_other": "stu_2"})
    retriever = StubRetriever([])

    with pytest.raises(NotFoundError):
        _service(retriever, repository, FakeLLMAdapter()).ask(
            student_id="stu_1", question="我有哪些课程", conversation_id="conv_other"
        )

    assert retriever.calls == []
    assert repository.appended == []


def test_keeps_given_conversation_id():
    result = _service(StubRetriever([]), StubRepository(), FakeLLMAdapter()).ask(
        student_id="stu_1", question="什么是多态？", conversation_id="conv_2"
    )
    assert result.conversation_id == "conv_2"


def test_foreign_conversation_id_is_rejected_without_writing():
    """A 传 B 的 conversationId：404，且不检索、不调模型、不写消息（契约 §2）。"""
    prompts: list[str] = []

    def responder(prompt: str, **kwargs: str) -> str:
        prompts.append(prompt)
        return "答案"

    repository = StubRepository(owners={"conv_b": "stu_2"})
    retriever = StubRetriever([_hit()])
    service = _service(retriever, repository, FakeLLMAdapter(responder=responder))

    with pytest.raises(NotFoundError):
        service.ask(student_id="stu_1", question="什么是多态？", conversation_id="conv_b")

    assert repository.appended == []
    assert retriever.calls == []
    assert prompts == []


def test_own_conversation_id_appends_to_existing():
    repository = StubRepository(owners={"conv_a": "stu_1"})

    result = _service(StubRetriever([_hit()]), repository, FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="什么是多态？", conversation_id="conv_a"
    )

    assert result.conversation_id == "conv_a"
    assert len(repository.appended) == 2
    assert repository.owner_calls == ["conv_a"]


def test_unknown_conversation_id_is_treated_as_new_session():
    """不存在 → 按新会话处理，但仍沿用它当分组键，否则前端拿不到自己的历史。"""
    repository = StubRepository(owners={})

    result = _service(StubRetriever([]), repository, FakeLLMAdapter()).ask(
        student_id="stu_1", question="什么是多态？", conversation_id="conv_brand_new"
    )

    assert result.conversation_id == "conv_brand_new"
    assert repository.owner_calls == ["conv_brand_new"]
    assert len(repository.appended) == 2


def test_relative_floor_is_read_from_injected_config():
    """0.84 已移到 Settings；同一组命中用不同比例，证明这个参数真被用上而非仅存着。"""
    hits = [_hit(0.90), _hit(0.70)]

    def ask_with(floor: float):
        return _service(
            StubRetriever(hits),
            StubRepository(),
            FakeLLMAdapter(["答案"]),
            relative_score_floor=floor,
        ).ask(student_id="stu_1", question="什么是多态？")

    # 0.90 × 0.84 = 0.756 > 0.70，第二条被判为噪音
    assert len(ask_with(0.84).sources) == 1
    # 0.90 × 0.50 = 0.45 < 0.70，两条都留
    assert len(ask_with(0.50).sources) == 2


def test_llm_failure_raises_503_and_saves_nothing():
    def boom(prompt: str, **kwargs: str) -> str:
        raise RuntimeError("upstream timeout")

    repository = StubRepository()
    llm = FakeLLMAdapter(responder=boom)
    service = _service(StubRetriever([_hit()]), repository, llm)

    with pytest.raises(LLMUnavailableError):
        service.ask(student_id="stu_1", question="什么是多态？")
    assert repository.appended == []
    # 需求 §11.1 要求「重试一次」：失败路径也应该是两次调用，而不是一次就放弃
    assert len(llm.calls) == 2


def test_llm_failure_is_retried_once_then_succeeds():
    """第一次超时、第二次成功：用户拿到正常回答，且不因重试多写消息。"""
    attempts: list[int] = []

    def flaky(prompt: str, **kwargs: str) -> str:
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("upstream timeout")
        return "多态指同一接口在不同类型上有不同实现。"

    repository = StubRepository()
    result = _service(StubRetriever([_hit()]), repository, FakeLLMAdapter(responder=flaky)).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert len(attempts) == 2
    assert result.answer.startswith("多态")
    assert len(repository.appended) == 2  # 用户 + 助手各一条


def test_empty_completion_also_triggers_retry():
    """空正文同样算失败：模型偶发空响应时重试，而不是直接 503。"""
    answers = iter(["", "多态指同一接口在不同类型上有不同实现。"])

    def empty_then_ok(prompt: str, **kwargs: str) -> str:
        return next(answers)

    repository = StubRepository()
    result = _service(
        StubRetriever([_hit()]), repository, FakeLLMAdapter(responder=empty_then_ok)
    ).ask(student_id="stu_1", question="什么是多态？")

    assert result.answer.startswith("多态")
    assert len(repository.appended) == 2


def test_blank_question_is_rejected():
    with pytest.raises(BadRequestError):
        _service(StubRetriever([]), StubRepository(), FakeLLMAdapter()).ask(
            student_id="stu_1", question="   "
        )


def test_low_confidence_hits_are_dropped():
    """绝对阈值之上，还要与最佳命中差距不大，否则「依据」会混进无关章节。"""
    retriever = StubRetriever([_hit(0.80), _hit(0.60)])
    result = _service(retriever, StubRepository(), FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert len(result.sources) == 1
    assert result.sources[0].score == 0.8


def test_close_hits_are_kept():
    retriever = StubRetriever([_hit(0.80), _hit(0.75)])
    result = _service(retriever, StubRepository(), FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert len(result.sources) == 2


def test_get_missing_conversation_raises_404():
    service = _service(StubRetriever([]), StubRepository(messages=([], 0)), FakeLLMAdapter())
    with pytest.raises(NotFoundError) as exc:
        service.get_conversation(conversation_id="conv_x", student_id="stu_1", page=1, page_size=20)
    assert exc.value.code == 40400


def test_delete_missing_conversation_raises_404():
    service = _service(StubRetriever([]), StubRepository(deleted=0), FakeLLMAdapter())
    with pytest.raises(NotFoundError):
        service.delete_conversation(conversation_id="conv_x", student_id="stu_1")


def test_list_conversations_returns_repository_page():
    """时间格式化归接口层，应用层只把仓储的一页原样交出（不重拼 dict）。"""
    page = ConversationPage(
        items=[
            ConversationSummary(
                conversation_id="conv_2",
                last_message="多态指……",
                message_count=4,
                updated_at=datetime(2026, 12, 10, 4, 0, 0),
            )
        ],
        total=1,
        page=1,
        page_size=20,
    )
    service = _service(StubRetriever([]), StubRepository(page=page), FakeLLMAdapter())

    data = service.list_conversations(student_id="stu_1", page=1, page_size=20)

    assert data is page
    assert data.total == 1
    assert data.items[0].updated_at == datetime(2026, 12, 10, 4, 0, 0)
    assert data.page_size == 20


def test_blank_student_id_is_rejected():
    """空白 studentId 必须当参数错误抛，不能一路查到「没有会话」。"""
    with pytest.raises(BadRequestError):
        _service(StubRetriever([]), StubRepository(), FakeLLMAdapter()).ask(
            student_id="   ", question="什么是多态？"
        )


# ---------------- 多轮上下文 ----------------

class QueryAwareRetriever:
    """按查询词返回不同结果，用来验证「借上文失败后退回原问题」。"""

    def __init__(self, mapping: dict[str, list[RetrievedChunk]]) -> None:
        self._mapping = mapping
        self.calls: list[str] = []

    def search(self, query: str, *, top_k: int, score_threshold: float):
        self.calls.append(query)
        return list(self._mapping.get(query, []))


def _history(*pairs: tuple[str, str]) -> list:
    return [
        MessageRecord(
            message_id=f"m_{index}",
            conversation_id="conv_1",
            student_id="stu_1",
            role=role,
            message=message,
            create_time=datetime(2026, 12, 11, 3, 0, index),
        )
        for index, (role, message) in enumerate(pairs)
    ]


def test_follow_up_borrows_previous_question_for_retrieval():
    """「它俩哪个更快」没有主题词，检索词必须并上上一轮的问题。"""
    repository = StubRepository(
        recent=_history(
            ("user", "列表和元组有什么区别？"),
            ("assistant", "列表可变，元组不可变。"),
        )
    )
    retriever = StubRetriever([_hit()])
    llm = FakeLLMAdapter(["答案"])

    _service(retriever, repository, llm).ask(
        student_id="stu_1", question="它俩哪个更快", conversation_id="conv_1"
    )

    query = retriever.calls[0][0]
    assert "列表和元组有什么区别" in query
    assert "它俩哪个更快" in query
    # 历史也必须进 prompt，否则模型不知道「它俩」指什么
    assert "对话上文" in llm.calls[0]["prompt"]
    assert "列表可变，元组不可变。" in llm.calls[0]["prompt"]


def test_independent_question_does_not_borrow_history_for_retrieval():
    """「微积分怎么求导」自带对象，是独立问题，检索词不能拼上一轮。

    历史仍然带着（见下一条），但**检索**不能借：借了会把上一轮的话题词混进
    向量查询，实测能把封装类的题拉去 Anaconda。
    """
    repository = StubRepository(recent=_history(("user", "列表和元组有什么区别？")))
    retriever = StubRetriever([_hit()])

    _service(retriever, repository, FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="微积分怎么求导", conversation_id="conv_1"
    )

    assert retriever.calls == [("微积分怎么求导", 3, 0.5)]


def test_history_sits_after_contexts_in_prompt():
    """历史必须在**资料之后**：放最前面会让模型判成跑题、只输出 NO_CONTENT。

    12-14 实测（768）：同一问题、同一份资料，历史在前 → NO_CONTENT；挪到资料
    后面 → 正常作答；只留上一轮问题（更短）也照样 NO_CONTENT。所以这不是排版
    偏好，是唯一挡住那个误判的机制，谁把 `{history}` 挪回开头这条就会挂。
    """
    repository = StubRepository(
        recent=_history(("user", "集合怎么去重"), ("assistant", "集合适合去重。"))
    )
    llm = FakeLLMAdapter(["答案"])

    _service(StubRetriever([_hit()]), repository, llm).ask(
        student_id="stu_1", question="Python 的封装", conversation_id="conv_1"
    )

    prompt = llm.calls[0]["prompt"]
    # 用历史段的标题行判断，不能按「对话上文」——模板第 6 条本身就提到这个词。
    marker = "不能当作知识依据"
    assert marker in prompt, "历史必须带着：不带它，漏判的短追问会照着跑偏的资料编答案"
    assert prompt.index("课程资料") < prompt.index(marker)
    assert prompt.index(marker) < prompt.index("回答要求")


@pytest.mark.parametrize("question", ["再举个例子", "举个例子", "为什么", "详细点", "再说说"])
def test_bare_follow_up_phrase_borrows_context(question):
    """整句就是追问、自己没主题词的，必须借上文。

    12-14 实测：「再举个例子」不被认成追问时，检索命中「7.5 再看一个非常常见的
    例子」，模型就照着**广播规则**作答——答错了话题却不兜底，比兜底更危险。
    """
    assert qa_service._needs_context(question) is True


@pytest.mark.parametrize("question", ["集合怎么去重", "为什么列表不可变", "举个关于封装的具体例子"])
def test_question_with_own_subject_is_not_follow_up(question):
    """自带主题的句子不算追问——「怎么/为什么」出现在有对象的句子里时不能借上文。"""
    assert qa_service._needs_context(question) is False


@pytest.mark.parametrize(
    "question",
    ["第 4 步是什么？", "第三步呢", "刚才说的那个再讲一遍", "上面提到的第二个点是什么"],
)
def test_ordinal_follow_up_borrows_context(question):
    """序号型追问自己没有主题词，必须借上文。

    12-14 实测：「第 4 步是什么？」三轮全部走兜底。旧判定只认指代词和「呢/吗/吧」
    结尾，这种省略主语的问法两头都不沾。
    """
    assert qa_service._needs_context(question) is True


@pytest.mark.parametrize("question", ["第二章讲什么", "第四章有几节"])
def test_chapter_ordinal_is_not_follow_up(question):
    """「第 N 章」自带对象，是独立问题，不能当成追问借上文。"""
    assert qa_service._needs_context(question) is False


def test_follow_up_retrieves_new_concept_separately():
    """追问要查两次：带上文那次给「它」找对象，去代词那次给新概念占位。

    12-14 实测「它和封装有什么区别？」：只拼上文时返回的全是多态的切片，
    封装一条都进不来，模型于是答「资料中未出现封装」——而资料里就有封装。
    """
    retriever = QueryAwareRetriever(
        {
            "什么是多态？ 它和封装有什么区别？": [_chunk("面向对象编程 > 4. 多态", 0.55)],
            "封装有什么区别": [_chunk("面向对象编程 > 2. 封装", 0.50)],
        }
    )
    repository = StubRepository(recent=_history(("user", "什么是多态？")))
    llm = FakeLLMAdapter(["答案"])

    _service(retriever, repository, llm).ask(
        student_id="stu_1", question="它和封装有什么区别？", conversation_id="conv_1"
    )

    # 两次检索，第二次是去掉「它」之后的句子
    assert retriever.calls == ["什么是多态？ 它和封装有什么区别？", "封装有什么区别"]
    prompt = llm.calls[0]["prompt"]
    assert "2. 封装" in prompt
    assert "4. 多态" in prompt


def test_follow_up_skips_second_search_without_topic():
    """去掉指代词后什么都不剩时，不要再查一次——只会带回无关切片。"""
    retriever = QueryAwareRetriever({"列表和元组有什么区别？ 它呢": [_hit()]})
    repository = StubRepository(recent=_history(("user", "列表和元组有什么区别？")))

    _service(retriever, repository, FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="它呢", conversation_id="conv_1"
    )

    assert retriever.calls == ["列表和元组有什么区别？ 它呢"]


def test_other_word_is_not_treated_as_pronoun():
    """「其他」里的「它」不是指代。"""
    repository = StubRepository(recent=_history(("user", "列表和元组有什么区别？")))
    retriever = StubRetriever([_hit()])

    _service(retriever, repository, FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="其他语言有什么特点", conversation_id="conv_1"
    )

    assert retriever.calls[0][0] == "其他语言有什么特点"


def test_new_conversation_has_no_history():
    """不传 conversationId 时不查历史，prompt 里也不该出现上文段。"""
    repository = StubRepository(recent=_history(("user", "上一个问题")))
    llm = FakeLLMAdapter(["答案"])

    _service(StubRetriever([_hit()]), repository, llm).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert repository.recent_calls == []
    # 不能按「对话上文」这个词断言——模板第 6 条本身就提到它。用历史段的标题行判断。
    assert "不能当作知识依据" not in llm.calls[0]["prompt"]


def test_follow_up_falls_back_to_original_question():
    """借上文检索不到时退回原问题，不能把上一轮话题硬塞给一个独立问题。"""
    retriever = QueryAwareRetriever({"它呢": [_hit()]})
    repository = StubRepository(recent=_history(("user", "列表和元组有什么区别？")))

    _service(retriever, repository, FakeLLMAdapter(["答案"])).ask(
        student_id="stu_1", question="它呢", conversation_id="conv_1"
    )

    assert retriever.calls == ["列表和元组有什么区别？ 它呢", "它呢"]


def test_history_is_truncated_before_prompt():
    """长回答不能整段塞进 prompt，单条按 HISTORY_MESSAGE_CHARS 截断。"""
    long_answer = "很长的回答" * 200
    repository = StubRepository(
        recent=_history(("user", "列表和元组有什么区别？"), ("assistant", long_answer))
    )
    llm = FakeLLMAdapter(["答案"])

    _service(StubRetriever([_hit()]), repository, llm).ask(
        student_id="stu_1", question="它俩哪个更快", conversation_id="conv_1"
    )

    prompt = llm.calls[0]["prompt"]
    assert long_answer not in prompt
    assert "很长的回答…" in prompt


def test_sources_cleared_when_model_says_no_content():
    """模型判定资料完全答不了（NO_CONTENT）时，退回固定文案且不挂依据。"""
    llm = FakeLLMAdapter(["NO_CONTENT"])

    result = _service(StubRetriever([_hit()]), StubRepository(), llm).ask(
        student_id="stu_1", question="微积分怎么求导"
    )

    assert result.sources == []
    assert result.answer == FALLBACK_ANSWER


def test_partial_answer_keeps_sources():
    """只答一部分（资料没覆盖某个角度）时，依据必须保留，不能误清。"""
    llm = FakeLLMAdapter(["资料里没有比较速度的内容，但列表可变、元组不可变。"])

    result = _service(StubRetriever([_hit()]), StubRepository(), llm).ask(
        student_id="stu_1", question="它俩哪个更快"
    )

    assert len(result.sources) == 1


def test_sources_kept_when_answer_has_content():
    """正常回答不能被误清依据。"""
    llm = FakeLLMAdapter(["多态指同一接口在不同类型上有不同实现。"])

    result = _service(StubRetriever([_hit()]), StubRepository(), llm).ask(
        student_id="stu_1", question="什么是多态？"
    )

    assert len(result.sources) == 1
