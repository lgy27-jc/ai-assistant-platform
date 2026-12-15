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
from contexts.sales_assistant.domain.models import ChatResult, ChatTurn
from contexts.sales_assistant.domain.ports import Catalog, ConversationRepository, FaqSearch
from contexts.sales_assistant.domain.rules import (
    CONTACT_EXAMPLE_PHONE,
    confirms_registration,
    contact_from,
    course_intro,
    name_key,
    redact_contacts,
    registration_contact,
    requests_human_support,
)
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)
COURSE_SYNC_NOTICE = "课程信息稍后同步"
CONTACT_INVITATION = "如需顾问帮您选课，可以留下姓氏和手机号或微信号。"
CONTACT_EXAMPLE = f"例如「刘先生/女士，{CONTACT_EXAMPLE_PHONE}」。"


def _course_selection(tools: ToolSession) -> Answer:
    course = tools.courses[0]
    guide = tools.policy.course_guide
    title = f"《{course.title}》"
    if tools.listed_job:
        title = f"{guide.single_course.format(job=tools.listed_job)}\n{title}"
    if course.durationMinutes and course.durationMinutes > 0:
        hours, minutes = divmod(course.durationMinutes, 60)
        duration = f"{hours} 小时" if hours else ""
        if minutes:
            duration = f"{duration} {minutes} 分钟".strip()
        title += f"共 {duration}。"

    intro = course_intro(course.description, guide.intro_chars) or guide.missing_intro
    return Answer(answer=f"{title}\n{intro}", invited_contact=tools.can_invite_contact)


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

        before = self.repository.load(
            turn.conversationId, turn.userId, history_turns=self.agent.policy.history_turns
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
        try:
            final_plan, observations = self._act(tools, dialog)
            if tools.handoff_recorded and not tools.support_provided:
                observations.append(tools.call(Plan(action="human")))
            response = self._guided_answer(tools, final_plan, observations) or self.agent.respond(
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
                response = _course_selection(tools)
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
    def _guided_answer(tools: ToolSession, plan: Plan, observations: list[dict]) -> Answer | None:
        """用已核实的结果回应选课和单独拒绝留资，其他问题按本轮意图回答。"""
        guide = tools.policy.course_guide
        if plan.declined_contact and plan.action == "respond" and not observations:
            support = tools.call(Plan(action="human"))
            return Answer(
                answer=guide.contact_declined.format(support_phone=support["support_phone"])
            )
        if not observations or tools.pending_contact:
            return None
        last = observations[-1]
        if last["status"] == "category_unavailable":
            return Answer(answer="暂时无法核实课程，请稍后重试或联系人工顾问。")
        if last["status"] == "empty_direction":
            return Answer(answer=guide.empty_direction.format(direction=last["direction"]))
        if last["status"] == "empty_category":
            return Answer(answer=guide.empty_category.format(job=last["job"]))
        if last.get("tool") == "list_courses" and tools.table:
            if tools.table.kind == "direction":
                return Answer(answer=guide.directions)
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
        if len(courses) == 1:
            if last.get("detail_mode") == "question":
                return None
            return _course_selection(tools)
        return Answer(
            answer=f"共找到 {len(courses)} 门课程。请点击下表中的课名，或直接回复序号。",
            invited_contact=tools.can_invite_contact,
        )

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
        # 通过联系方式校验后再附上邀请，刚展示过填写示例就不重复。
        if invited_contact:
            if len(tools.courses) == 1:
                answer += f"\n\n{tools.policy.course_guide.course_invitation}"
            else:
                answer += f"\n{CONTACT_INVITATION}"
            if not tools.focus.invitedJobId and not tools.focus.invitedCourseIds:
                answer += f"\n{CONTACT_EXAMPLE}"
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
        # 重新点名已选的上级和直接选表格行一样，按真实 ID 回到该层，不能补回下级。
        if tools.focus.direction and name_key(text) == name_key(tools.focus.direction):
            browse = Plan(action="list_courses", scope="direction")
            return Plan(action="respond"), [tools.call(browse)]
        if tools.focus.job and name_key(text) == name_key(tools.focus.job):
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
