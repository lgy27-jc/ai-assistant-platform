"""受限 ReAct 对话和 SQLite 回执提交。"""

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
from contexts.sales_assistant.application.tools import ToolSession
from contexts.sales_assistant.domain.models import ChatResult, ChatTurn, CourseInfo
from contexts.sales_assistant.domain.ports import Catalog, ConversationRepository, FaqSearch
from contexts.sales_assistant.domain.rules import (
    CONTACT_EXAMPLE_PHONE,
    confirms_registration,
    contact_from,
    name_key,
    redact_contacts,
    registration_contact,
    requests_course_list,
    requests_human_support,
)
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)
COURSE_SYNC_NOTICE = "课程信息稍后同步"
CONTACT_INVITATION = (
    "如需顾问帮您选课，可以留下姓氏和手机号或微信号。\n"
    f"例如「刘先生/女士，{CONTACT_EXAMPLE_PHONE}」。"
)


def _course_selection(course: CourseInfo) -> str:
    title = f"《{course.title}》"
    if course.durationMinutes is None or course.durationMinutes <= 0:
        return f"您选的是{title}。您想先了解这门课的哪些内容？"
    hours, minutes = divmod(course.durationMinutes, 60)
    duration = f"{hours} 小时" if hours else ""
    if minutes:
        duration = f"{duration} {minutes} 分钟".strip()
    return f"{title}共 {duration}。\n您想先了解课程内容，还是估算一下多久能学完？"


class SalesService:
    def __init__(
        self, repository: ConversationRepository, catalog: Catalog, faq: FaqSearch, llm: ModelSource
    ):
        self.repository = repository
        self.catalog = catalog
        self.faq = faq
        self.agent = ConsultingAgent(llm, agent_policy())

    def chat(self, turn: ChatTurn) -> ChatResult:
        replayed = self.repository.replay(turn)
        if replayed is not None:
            logger.info(
                "sales chat replayed", intent=replayed.intent, lead_captured=replayed.leadCaptured
            )
            return replayed

        before = self.repository.load(turn.conversationId, turn.userId)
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
        try:
            final_plan, observations = self._act(tools, dialog)
            if tools.handoff_recorded and not tools.support_provided:
                observations.append(tools.call(Plan(action="human")))
            response = self._course_answer(tools, observations) or self.agent.respond(
                {
                    **dialog,
                    "final_action": final_plan.action,
                    "note": redact_contacts(final_plan.note or ""),
                    "observations": observations,
                    "selected_option": self._client_option(tools),
                    "current_course": tools.focus.courseTitle,
                    "can_invite_contact": tools.can_invite_contact,
                }
            )
        except ModelCallFailed:
            # 只降级已经执行并核实的工具结果。没有登记决定时不凭手机号补办留资。
            if tools.handoff_recorded and not tools.support_provided:
                tools.call(Plan(action="human"))
            if len(tools.courses) == 1:
                response = Answer(answer=_course_selection(tools.courses[0]))
            elif tools.table:
                response = Answer(answer="请从下表选择您想了解的项目。")
            elif tools.pending_contact or tools.support_provided:
                response = Answer(answer="")
            elif tools.faq_unavailable or tools.course_not_found or tools.selection_expired:
                response = Answer(answer="暂时无法核实。")
            else:
                raise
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

    @staticmethod
    def _course_answer(tools: ToolSession, observations: list[dict]) -> Answer | None:
        """列表和选课只做引导，内容追问交给模型根据本轮核实的详情回答。"""
        if not observations or tools.pending_contact:
            return None
        last = observations[-1]
        if last["status"] == "category_unavailable":
            return Answer(answer="暂时无法核实课程，请稍后重试或联系人工顾问。")
        if last["status"] == "empty_category":
            return Answer(answer="该分类暂无上架课程，您可以看看其他分类。")
        if last.get("tool") == "list_courses" and tools.table:
            if tools.table.kind == "direction":
                return Answer(answer="请先选择您感兴趣的课程方向，也可以直接回复序号。")
            if tools.table.kind == "job":
                return Answer(
                    answer=f"您已选择「{tools.focus.direction}」，请再选一个课程分类，或直接回复序号。"
                )

        courses = tools.courses
        if not courses or last.get("tool") not in {
            "catalog",
            "choose",
            "list_courses",
            "course_detail",
        }:
            return None
        if len(courses) > 1:
            answer = f"共找到 {len(courses)} 门课程。请点击下表中的课名，或直接回复序号。"
        else:
            course = courses[0]
            text = name_key(tools.turn.message).strip("《》")
            if (
                last["tool"] in {"course_detail", "choose"}
                and not tools.turn.selection
                and not text.isdecimal()
                and text not in {name_key(course.title), name_key(course.courseId)}
            ):
                return None
            answer = _course_selection(course)
        invite = tools.can_invite_contact and not tools.catalog_degraded
        return Answer(answer=answer, invited_contact=invite)

    def _reply_text(self, tools: ToolSession, response: Answer) -> tuple[str, bool]:
        answer = response.answer
        invited_contact = response.invited_contact
        if tools.selection_expired:
            answer = (
                "暂时无法核实这个选项，请稍后重试。"
                if tools.catalog_degraded
                else "没有找到这个选项，请刷新课程列表后重新选择。"
            )
            invited_contact = False
        elif tools.course_not_found:
            answer = (
                "暂时无法核实课程，请稍后重试或联系人工顾问。"
                if tools.catalog_degraded
                else "暂时没有找到匹配的课程。"
            )
            invited_contact = tools.can_invite_contact
        elif tools.faq_unavailable:
            answer = "暂时无法核实这项信息，请稍后重试或联系人工顾问。"
            invited_contact = False
        elif confirms_registration(answer):
            answer = "" if tools.pending_contact else "小聪可以继续帮您了解课程和报名。"
            invited_contact = False

        allowed_phone = tools.policy.support_phone if tools.support_provided else None
        if allowed_phone and allowed_phone not in answer:
            answer += f"您可以拨打 {allowed_phone} 联系人工顾问。"
        if (
            (not answer and tools.pending_contact is None)
            or contact_from(answer.replace(allowed_phone, "") if allowed_phone else answer)
            or (invited_contact and not tools.can_invite_contact)
        ):
            raise LLMUnavailableError()
        if tools.catalog_degraded and COURSE_SYNC_NOTICE not in answer:
            answer = f"{COURSE_SYNC_NOTICE}。{answer}"
        # 只在模型输出通过联系方式校验后追加固定示例，不给模型生成的号码放行。
        if invited_contact:
            answer += f"\n{CONTACT_INVITATION}"
        return answer, invited_contact

    def _act(self, tools: ToolSession, dialog: dict) -> tuple[Plan, list[dict]]:
        if tools.turn.selection:
            # 按当前访客和会话取出的快照是点击的唯一依据，不能用消息文本替换无效行。
            return Plan(action="respond"), [tools.call(Plan(action="choose"))]
        text = dialog["question"]
        if text.isdecimal() and len(text) <= 4 and tools.option_table:
            return Plan(action="respond"), [tools.call(Plan(action="choose", number=int(text)))]
        if tools.option_table:
            rows = choice_rows(
                tools.option_table, item_id=None, number=None, name=text.strip("《》")
            )
            if len(rows) == 1:
                choice = Plan(action="choose", item_id=rows[0].itemId)
                return Plan(action="respond"), [tools.call(choice)]
        if requests_course_list(text):
            return Plan(action="respond"), [tools.call(Plan(action="list_courses"))]
        if text.isascii() and text.isdecimal() and 16 <= len(text) <= 64:
            return Plan(action="respond"), [tools.call(Plan(action="course_detail", course=text))]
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
            plan = self.agent.decide(
                {
                    **dialog,
                    "state": state,
                    "observations": observations,
                    "selected_option": self._client_option(tools),
                    "option_table": tools.option_table.model_dump(mode="json")
                    if tools.option_table
                    else None,
                    "contact_present": tools.contact is not None,
                    "client_direction": redact_contacts(tools.turn.direction or ""),
                    "client_job": redact_contacts(tools.turn.job or ""),
                }
            )
            if plan.declined_contact:
                tools.decline_contact()
            if plan.action in FINAL_ACTIONS:
                return plan, observations
            key = plan.model_dump_json(exclude={"note", "declined_contact"})
            if key in seen:
                observations.append({"tool": plan.action, "status": "repeated_action"})
                return Plan(action="respond"), observations
            seen.add(key)
            observations.append(tools.call(plan))
            if observations[-1]["status"] in {"empty_category", "category_unavailable"}:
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
