"""受限 ReAct 对话和 SQLite 回执提交。"""

import re
from collections.abc import Generator

from contexts.sales_assistant.application.agent import (
    FINAL_ACTIONS,
    Answer,
    ConsultingAgent,
    ModelCallFailed,
    ModelSource,
    Plan,
    agent_policy,
)
from contexts.sales_assistant.application.choices import choice_rows
from contexts.sales_assistant.application.guidance import (
    browsing_alternatives,
    course_recommendation,
    faq_intent,
    refuses_contact,
)
from contexts.sales_assistant.application.tools import ToolSession
from contexts.sales_assistant.domain.models import ChatResult, ChatTurn
from contexts.sales_assistant.domain.ports import Catalog, ConversationRepository, FaqSearch
from contexts.sales_assistant.domain.rules import (
    confirms_registration,
    contact_from,
    explicit_registration,
    name_key,
    redact_contacts,
    registration_contact,
    requests_human_support,
)
from shared.common.exception import ExternalServiceError, LLMUnavailableError
from shared.common.util.reply import final_reply
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)
COURSE_SYNC_NOTICE = "课程信息稍后同步"
COURSE_UNAVAILABLE = "抱歉，我暂时无法核实课程信息。您可以稍后再试，也可以联系顾问。"


class SalesService:
    def __init__(
        self, repository: ConversationRepository, catalog: Catalog, faq: FaqSearch, llm: ModelSource
    ):
        self.repository = repository
        self.catalog = catalog
        self.faq = faq
        self.agent = ConsultingAgent(llm, agent_policy())

    def chat(self, turn: ChatTurn) -> ChatResult:
        return final_reply(self.chat_stream(turn, stream=False))

    def chat_stream(
        self, turn: ChatTurn, *, stream: bool = True
    ) -> Generator[str, None, ChatResult]:
        replayed = self.repository.replay(turn)
        if replayed is not None:
            logger.info(
                "sales chat replayed", intent=replayed.intent, lead_captured=replayed.leadCaptured
            )
            return replayed

        before = self.repository.load(
            turn.conversationId, turn.userId, history_turns=self.agent.policy.history_turns
        )
        if turn.leadForm is not None:
            # 表单提交是独立的明确操作，课程归属只取服务端会话。明文只进线索仓储。
            focus = before.focus.model_copy(
                update={"contactCaptured": True, "awaitingContact": False}
            )
            return self.repository.save(
                turn=turn,
                before=before,
                focus=focus,
                user_text="我刚刚提交了联系方式！",
                result=ChatResult(
                    conversationId=turn.conversationId,
                    intent="lead_capture",
                    direction=focus.direction,
                    job=focus.for_contact().job,
                    answer="",
                    continueTableId=focus.lastTableId if focus.emptyInterest else None,
                ),
                contact=turn.leadForm.to_contact(),
            )
        question = redact_contacts(turn.message)
        table_id = turn.selection.tableId if turn.selection else before.focus.lastTableId
        option_table = (
            self.repository.table(turn.conversationId, turn.userId, table_id) if table_id else None
        )
        tools = ToolSession(
            turn=turn,
            focus=before.focus,
            catalog=self.catalog,
            faq=self.faq,
            policy=self.agent.policy,
            option_table=option_table,
            contact=registration_contact(turn.message),
        )
        dialog = {"question": question, "history": self.agent.history(before)}
        tools.handoff_recorded = requests_human_support(question)
        if refuses_contact(question):
            tools.decline_contact()
        try:
            final_plan, observations = self._act(tools, dialog)
            if tools.handoff_recorded and not tools.support_provided:
                observations.append(tools.call(Plan(action="human")))
            response = self._guided_answer(tools, final_plan, observations, dialog)
            if response is None:
                payload = {
                    **dialog,
                    "final_action": final_plan.action,
                    "note": redact_contacts(final_plan.note or ""),
                    "observations": observations,
                    "selected_option": self._client_option(tools),
                    "current_course": tools.focus.courseTitle,
                    "can_invite_contact": tools.can_invite_contact,
                }
                # 留资确认由事务生成，顾问电话和异常提示由服务端替换，均不可提前输出。
                if stream and not (
                    tools.contact
                    or tools.pending_contact
                    or tools.support_provided
                    or tools.handoff_recorded
                    or tools.catalog_degraded
                    or tools.selection_expired
                    or tools.course_not_found
                    or tools.faq_missed
                    or tools.faq_unavailable
                ):
                    response = yield from self.agent.respond_stream(payload)
                else:
                    response = self.agent.respond(payload)
        except ModelCallFailed:
            response = self._fallback(tools, dialog)
        answer, invited_contact = self._reply_text(tools, response)
        tools.finish(invited_contact=invited_contact)

        committed = self.repository.save(
            turn=turn,
            before=before,
            focus=tools.focus,
            user_text=question,
            result=tools.result(answer),
            contact=tools.pending_contact,
        )
        logger.info(
            "sales chat completed", intent=committed.intent, lead_captured=committed.leadCaptured
        )
        return committed

    def _fallback(self, tools: ToolSession, dialog: dict) -> Answer:
        """仅采用有明确依据的操作。降级查询也走相同的会话与幂等事务。"""
        text = dialog["question"]
        if tools.handoff_recorded:
            tools.call(Plan(action="human"))
        if tools.contact and not tools.pending_contact:
            direct_reply = (
                tools.focus.awaitingContact
                and not tools.focus.declinedContact
                and re.fullmatch(
                    r"(?:\[称呼已隐藏\],\s*)?(?:\[手机号已隐藏\]|微信\[已隐藏\])", text
                )
            )
            if direct_reply or explicit_registration(tools.turn.message):
                tools.prepare_lead(Plan(action="capture_lead"))
        if tools.pending_contact:
            return Answer(answer="")
        if (
            tools.selection_expired
            or tools.course_not_found
            or tools.faq_unavailable
            or tools.faq_missed
        ):
            return Answer(answer="抱歉，这一点我暂时还没法确认。")
        if tools.duration_reply:
            return Answer(answer=tools.duration_reply)
        if tools.courses:
            return course_recommendation(tools, dialog=dialog)
        if tools.table and not tools.faq_entries:
            return Answer(answer="您想先了解哪一项呢？点一下或回我序号就好。")
        if tools.support_provided and not tools.faq_entries:
            return Answer(answer="")
        if not tools.faq_entries and (intent := faq_intent(text)):
            tools.search_faq(intent)
        if tools.faq_entries:
            return Answer(
                answer=redact_contacts(tools.faq_entries[0].answer),
                invited_contact=tools.can_invite_contact,
            )
        if tools.faq_missed or tools.faq_unavailable:
            return Answer(answer="抱歉，这一点我暂时还没法确认。")
        if tools.focus.declinedContact and refuses_contact(text):
            return Answer(answer=tools.policy.course_guide.contact_declined)
        guide = tools.policy.course_guide
        # 首页快捷问题也要能在模型暂不可用时打开已核实的一级方向。
        direction = re.sub(r"^(?:我)?想学(?:习)?", "", text).strip().rstrip("。?!")
        if browsing_alternatives(tools, text):
            observation = tools.call(Plan(action="list_courses", scope="direction"))
        elif tools.category_hint and not tools.contact:
            observation = tools.call(Plan(action="catalog", **tools.category_hint))
        elif re.fullmatch(
            r"(?:你好|您好|想学编程|我想学编程|有哪些课|有什么课|课程有哪些)(?:程)?[?!。]?", text
        ):
            observation = tools.call(Plan(action="list_courses"))
        elif any(
            name_key(d.name) == name_key(direction) for d in tools.catalog.known_tree().directions
        ):
            observation = tools.call(Plan(action="catalog", direction=direction))
        else:
            tools.handoff_available = True
            tools.retryable = True
            tools.remember_question()
            return Answer(answer="抱歉，这个问题我暂时还没法确认。您可以稍后再试，也可以联系顾问。")
        if tools.courses:
            return course_recommendation(tools, dialog=dialog)
        if observation["status"] == "empty_category":
            return Answer(
                answer=guide.empty_category.format(job=observation["job"]),
                invited_contact=tools.can_invite_contact,
            )
        if tools.table:
            return Answer(
                answer=guide.jobs.format(direction=tools.focus.direction)
                if tools.table.kind == "job"
                else guide.directions.format(count=len(tools.table.rows))
            )
        return Answer(answer=COURSE_UNAVAILABLE)

    def _guided_answer(
        self, tools: ToolSession, plan: Plan, observations: list[dict], dialog: dict
    ) -> Answer | None:
        """用已核实的结果回应选课和单独拒绝留资，其他问题按本轮意图回答。"""
        guide = tools.policy.course_guide
        if plan.declined_contact and plan.action == "respond" and not observations:
            if tools.policy.support_phone:
                tools.call(Plan(action="human"))
            return Answer(answer=guide.contact_declined)
        if tools.support_provided and not tools.faq_entries:
            # 单独请求联系顾问时，联系方式和登记结果均由服务端生成。
            return Answer(answer="")
        if not observations:
            return None
        if tools.pending_contact:
            if tools.empty_job and not tools.catalog_degraded:
                return Answer(answer=guide.empty_category.format(job=tools.empty_job))
            if tools.courses:
                return course_recommendation(tools, dialog=dialog)
            return None
        if tools.faq_missed or tools.faq_unavailable:
            return Answer(answer="抱歉，这一点我暂时还没法确认。")
        # 就业承诺逐字采用已核实的材料，避免生成的措辞改变承诺。
        if tools.faq_entries and "包就业" in dialog["question"]:
            return Answer(
                answer=redact_contacts(tools.faq_entries[0].answer),
                invited_contact=tools.can_invite_contact,
            )
        last = observations[-1]
        if last.get("tool") == "contact_form":
            return Answer(
                answer="好呀，点一下「填写联系方式」，手机号和微信号填一个就好。",
                invited_contact=False,
            )
        if last["status"] == "category_unavailable":
            return Answer(answer=COURSE_UNAVAILABLE)
        if last["status"] == "empty_direction":
            return Answer(answer=guide.empty_direction.format(direction=last["direction"]))
        if last["status"] == "empty_category":
            return Answer(
                answer=guide.empty_category.format(job=last["job"]),
                invited_contact=tools.can_invite_contact,
            )
        if plan.action == "clarify" and (
            (tools.table and tools.table.kind == "direction") or last["status"] == "no_options"
        ):
            intro = (
                f"选方向不用着急。{redact_contacts(tools.faq_entries[0].answer)}\n"
                if tools.faq_entries
                else ""
            )
            prompt = "可以点一下感兴趣的方向，也可以" if tools.table else "可以"
            return Answer(answer=f"{intro}您最想用编程做什么呢？{prompt}直接跟我聊聊您的想法。")
        # 分类名与编号只出现在交互表格里，避免模型在表格上方再列一遍。
        if (
            last.get("tool") in {"catalog", "choose", "list_courses"}
            and last["status"] == "found"
            and tools.table
            and not tools.faq_entries
        ):
            if tools.table.kind == "direction":
                greeting = "你好！我是小聪～" if dialog["question"] in {"你好", "您好"} else ""
                return Answer(
                    answer=greeting + guide.directions.format(count=len(tools.table.rows))
                )
            if tools.table.kind == "job":
                return Answer(answer=guide.jobs.format(direction=tools.focus.direction))

        courses = tools.courses
        if not courses or last.get("tool") not in {
            "catalog",
            "choose",
            "list_courses",
            "course_detail",
        }:
            return None
        if last.get("detail_mode") == "question":
            return None
        # 已选定的课程直接展示原文，模型仅为新的分类或查课结果组织推荐。
        selected_row = last["tool"] == "choose" and not tools.listed_job
        return course_recommendation(
            tools, dialog=dialog, agent=None if selected_row else self.agent
        )

    def _reply_text(self, tools: ToolSession, response: Answer) -> tuple[str, bool]:
        answer = response.answer
        invited_contact = response.invited_contact
        if tools.support_provided:
            # 顾问渠道只由服务端提供，保留已核实的 FAQ 和下方的错误提示。
            answer = redact_contacts(tools.faq_entries[0].answer) if tools.faq_entries else ""
            invited_contact = False
        if tools.selection_expired:
            answer = (
                "抱歉，这个选项我暂时还没法确认，您稍后再试一下好吗？"
                if tools.catalog_degraded
                else "我没找到这个选项。麻烦您刷新一下课程列表，重新选择。"
            )
            invited_contact = False
        elif tools.course_not_found:
            answer = (
                COURSE_UNAVAILABLE
                if tools.catalog_degraded
                else "我暂时没有找到匹配的课程。您可以换个说法，我再帮您找找。"
            )
            invited_contact = tools.can_invite_contact
        elif tools.faq_unavailable:
            answer = "抱歉，我暂时无法核实这项信息。您可以稍后再试，也可以联系顾问。"
            invited_contact = False
        elif tools.faq_missed:
            answer = "这项说明我暂时没查到，您可以和顾问确认一下。"
            invited_contact = tools.can_invite_contact
        elif confirms_registration(answer):
            answer = (
                ""
                if tools.pending_contact
                else "关于课程和报名，您还想了解什么呢？我可以继续帮您看看。"
            )
            invited_contact = False

        allowed_phone = tools.policy.support_phone if tools.support_provided else None
        if tools.handoff_recorded:
            # 访客索取顾问电话，不代表同意留下本人的联系方式。
            invited_contact = False
        if allowed_phone:
            if tools.focus.declinedContact and not tools.handoff_recorded and not answer:
                answer = tools.policy.course_guide.contact_declined
            answer = f"{answer}\n顾问的联系电话是 {allowed_phone}。".strip()
        elif tools.handoff_recorded and not tools.pending_contact:
            answer += "暂时无法提供顾问电话，您可以继续在这里咨询。"
        elif tools.support_provided and not answer and not tools.pending_contact:
            answer = "您可以在这里继续咨询课程和报名问题。"
        if (
            (not answer and tools.pending_contact is None)
            or contact_from(answer.replace(allowed_phone, "") if allowed_phone else answer)
            or (invited_contact and not tools.can_invite_contact)
        ):
            raise LLMUnavailableError()
        if tools.catalog_degraded and COURSE_SYNC_NOTICE not in answer:
            answer = f"{COURSE_SYNC_NOTICE}。{answer}"
        if invited_contact:
            if len(tools.courses) == 1 and not tools.table:
                answer += f"\n\n{tools.policy.course_guide.course_invitation}"
            else:
                answer += f"\n{tools.policy.course_guide.contact_invitation}"
        return answer, invited_contact

    def _act(self, tools: ToolSession, dialog: dict) -> tuple[Plan, list[dict]]:
        if tools.turn.selection:
            # 按当前访客和会话取出的快照是点击的唯一依据，不能用消息文本替换无效行。
            return Plan(action="respond"), [tools.call(Plan(action="choose"))]
        text = dialog["question"]
        if text in {"我要联系顾问", "转人工"}:
            return Plan(action="respond"), [tools.call(Plan(action="human"))]
        if re.fullmatch(
            r"(?:我)?(?:想要|想|要|可以)?(?:留资|留个?联系方式|填写联系方式|登记联系方式)[?。!]?",
            text,
        ):
            tools.can_invite_contact = True
            return Plan(action="respond"), [{"tool": "contact_form", "status": "available"}]
        if text.isdecimal() and len(text) <= 4 and tools.option_table:
            return Plan(action="respond"), [tools.call(Plan(action="choose", number=int(text)))]
        if tools.option_table:
            rows = choice_rows(
                tools.option_table, item_id=None, number=None, name=text.strip("《》")
            )
            if len(rows) == 1:
                choice = Plan(action="choose", item_id=rows[0].itemId)
                return Plan(action="respond"), [tools.call(choice)]
        # 重新点名已选的上级和直接选表格行一样，按真实 ID 回到该层，不能补回下级。
        if tools.focus.direction and name_key(text) == name_key(tools.focus.direction):
            browse = Plan(action="list_courses", scope="direction")
            return Plan(action="respond"), [tools.call(browse)]
        if tools.focus.job and name_key(text) == name_key(tools.focus.job):
            return Plan(action="respond"), [tools.call(Plan(action="list_courses"))]
        if text.isascii() and text.isdecimal() and 16 <= len(text) <= 64:
            return Plan(action="respond"), [tools.call(Plan(action="course_detail", course=text))]
        # 确定性选项已在上面核验。自然语言业务问题先查问答库，再按需补查目录。
        if tools.contact and tools.category_hint and explicit_registration(tools.turn.message):
            # 明确要求登记且同时点名岗位，无需等模型先完成选课或留资两个动作。
            return Plan(action="respond"), [tools.call(Plan(action="capture_lead"))]
        intent = faq_intent(text)
        if not tools.contact and not tools.handoff_recorded:
            try:
                entries = tools.faq_lookup(tools.faq_question)
            except ExternalServiceError:
                entries = ()
            if re.fullmatch(
                r"(?:我)?想学(?:习)?编程(?:,?但?不知道(?:该)?选哪个方向(?:,?怎么办)?)?[。?!]?",
                name_key(text),
            ):
                tools.handoff_available = True
                tools.cite_faq(tuple(e for e in entries if "选哪个方向" in e.question)[:1])
                return Plan(action="clarify"), [{"tool": "catalog", **tools.offer_directions()}]
            dialog["faq_context"] = [
                {"question": redact_contacts(e.question), "answer": redact_contacts(e.answer)}
                for e in entries
            ]
            if re.fullmatch(
                r"(?:请问,?)?(?:我)?(?:零|0|没|没有)基础,?(?:应该|该|适合|可以|先)?"
                r"(?:学什么|怎么入门|能学吗|可以学吗|想学编程)[呢呀]?[。?!]?",
                name_key(text),
            ):
                # 保留答复阶段按 FAQ 组织的入门建议，编号和点击由真实目录快照处理。
                faq = tools.call(Plan(action="faq", intent="study_faq"))
                tools.offer_directions()
                return Plan(action="respond"), [faq]
        observations: list[dict] = []
        seen: set[str] = set()
        for _ in range(self.agent.policy.max_tool_steps):
            state = {
                key: value
                for key, value in tools.focus.model_dump(mode="json").items()
                if key
                in {
                    "directionId",
                    "direction",
                    "jobId",
                    "job",
                    "courseId",
                    "courseTitle",
                    "declinedContact",
                }
            }
            table = tools.active_table
            plan = self.agent.decide(
                {
                    **dialog,
                    "state": state,
                    "category_hint": tools.category_hint,
                    "observations": observations,
                    "selected_option": self._client_option(tools),
                    "option_table": table.model_dump(mode="json") if table else None,
                    "contact_present": tools.contact is not None,
                    "client_direction": redact_contacts(tools.turn.direction or ""),
                    "client_job": redact_contacts(tools.turn.job or ""),
                }
            )
            if plan.declined_contact:
                tools.decline_contact()
            if not observations and not tools.contact and not tools.handoff_recorded:
                if browsing_alternatives(tools, text):
                    return Plan(action="respond"), [
                        tools.call(Plan(action="list_courses", scope="direction"))
                    ]
                if (
                    intent
                    and plan.action not in {"out_of_scope", "duration"}
                    and plan.detail_mode != "question"
                ):
                    plan = intent
            if plan.action in FINAL_ACTIONS:
                return plan, observations
            # 同时提交联系方式时保留后续工具步骤，由模型判断是否需要登记。
            if not observations and tools.contact is None:
                listing = tools.browse_mentioned_job(plan)
                if listing is not None:
                    return Plan(action="respond"), [listing]
            key = plan.model_dump_json(exclude={"note", "declined_contact"})
            if key in seen:
                observations.append({"tool": plan.action, "status": "repeated_action"})
                return Plan(action="respond"), observations
            seen.add(key)
            observations.append(tools.call(plan))
            if plan.action in {"faq", "employment"} and not tools.contact:
                if observations[-1]["status"] != "found":
                    return Plan(action="respond"), observations
                if intent and not tools.handoff_recorded:
                    if "试听" in text:
                        observations.append(tools.call(Plan(action="human")))
                    return Plan(action="respond"), observations
            if observations[-1]["status"] in {
                "empty_direction",
                "empty_category",
                "category_unavailable",
            }:
                return Plan(action="respond"), observations
        observations.append({"status": "tool_step_limit"})
        return Plan(action="respond"), observations

    @staticmethod
    def _client_option(tools: ToolSession) -> dict | None:
        selection = tools.turn.selection
        if selection is None:
            return None
        table = tools.option_table
        if table:
            for row in table.rows:
                if row.itemId == selection.itemId:
                    return {"valid": True, "tableId": table.tableId, "itemId": row.itemId}
        return {"valid": False}
