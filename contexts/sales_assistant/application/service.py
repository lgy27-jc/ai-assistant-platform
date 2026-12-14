"""受限 ReAct 对话和 SQLite 回执提交。"""

from contexts.sales_assistant.application.agent import (
    FINAL_ACTIONS,
    Answer,
    ConsultingAgent,
    Plan,
    agent_policy,
)
from contexts.sales_assistant.application.tools import ToolSession
from contexts.sales_assistant.domain.models import ChatResult, ChatTurn
from contexts.sales_assistant.domain.ports import Catalog, ConversationRepository, FaqSearch
from contexts.sales_assistant.domain.rules import (
    confirms_registration,
    contact_from,
    redact_contacts,
    requests_human_support,
)
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)
COURSE_SYNC_NOTICE = "课程信息稍后同步"


class SalesService:
    def __init__(
        self, repository: ConversationRepository, catalog: Catalog, faq: FaqSearch, llm: LLMPort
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
            contact=contact_from(turn.message),
        )
        dialog = {"question": question, "history": self.agent.history(before)}
        final_plan, observations = self._act(tools, dialog)
        tools.handoff_recorded = requests_human_support(question)
        if tools.handoff_recorded and not tools.support_provided:
            observations.append(tools.call(Plan(action="human")))
        response = self.agent.respond(
            {
                **dialog,
                "final_action": final_plan.action,
                "note": redact_contacts(final_plan.note or ""),
                "observations": observations,
                "current_course": tools.focus.courseTitle,
                "can_invite_contact": tools.can_invite_contact,
            }
        )
        answer, invited_contact = self._reply_text(tools, response)
        if invited_contact:
            tools.focus = tools.focus.model_copy(update={"invitedJobId": tools.focus.jobId})
        if tools.handoff_recorded:
            unresolved = tools.focus.unresolved or tuple(
                msg["text"] for msg in dialog["history"] if msg["role"] == "user"
            )
            tools.focus = tools.focus.model_copy(update={"unresolved": unresolved or (question,)})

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

    def _reply_text(self, tools: ToolSession, response: Answer) -> tuple[str, bool]:
        answer = response.answer
        invited_contact = response.invited_contact
        if tools.course_not_found:
            answer = "暂时没有找到匹配的课程。"
            invited_contact = tools.can_invite_contact
            if invited_contact:
                answer += "您可以留下手机号或微信，方便顾问帮您查找。"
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
        return answer, invited_contact

    def _act(self, tools: ToolSession, dialog: dict) -> tuple[Plan, list[dict]]:
        observations: list[dict] = []
        seen: set[str] = set()
        # 客户端点击的选择引用已被服务端校验。模型有时会把二级分类名（如 “jquery”）
        # 误当课程名去做 course_detail 精确查找，从而误报“没有匹配课程”。
        # 记录该合法选择，首轮决策后强制改走 choose（导航），保证点击行为确定。
        verified_selection = self._client_option(tools)
        force_choose = bool(
            verified_selection and verified_selection.get("valid") and tools.option_table
        )

        for step in range(self.agent.policy.max_tool_steps):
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
                    "selected_option": verified_selection,
                    "option_table": tools.option_table.model_dump(mode="json")
                    if tools.option_table
                    else None,
                    "contact_present": tools.contact is not None,
                    "client_direction": redact_contacts(tools.turn.direction or ""),
                    "client_job": redact_contacts(tools.turn.job or ""),
                }
            )
            # 合法点击的首轮动作必须是导航 choose，避免模型误判成课程详情查询。
            if force_choose and step == 0 and plan.action not in {"choose", *FINAL_ACTIONS}:
                plan = Plan(action="choose")
            if plan.declined_contact:
                tools.focus = tools.focus.model_copy(update={"declinedContact": True})
                tools.can_invite_contact = False
            if plan.action in FINAL_ACTIONS:
                return plan, observations
            key = plan.model_dump_json(exclude={"note", "declined_contact"})
            if key in seen:
                observations.append({"tool": plan.action, "status": "repeated_action"})
                return Plan(action="respond"), observations
            seen.add(key)
            observations.append(tools.call(plan))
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
