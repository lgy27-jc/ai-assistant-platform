"""线索仓储与会话消息共用一个 SQLite 事务。"""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from contexts.sales_assistant.domain.models import ChatTurn, Contact, Focus, LeadView, TouchView
from contexts.sales_assistant.domain.rules import redact_remark
from contexts.sales_assistant.infrastructure.demo_tables import (
    DEMO_REP_IDS,
    LeadTouch,
    SalesAssignment,
    SalesContact,
    SalesCursor,
    SalesLeadEvent,
    SalesRep,
)
from shared.common.exception import BadRequestError, ForbiddenError, NotFoundError
from shared.common.util import mask_phone, new_id
from shared.infrastructure.db.models import Lead


class LeadStore:
    def __init__(self, db: Session):
        self.db = db

    def _lookup(self, kind: str, value: str | None) -> Lead | None:
        if value is None:
            return None
        contact = self.db.get(SalesContact, (kind, value))
        if contact:
            return self.db.get(Lead, contact.lead_id)

        # 旧数据只写过 Lead。按已知格式归档到最早的同一条线索。
        if kind == "phone":
            phone = func.replace(func.replace(Lead.phone, " ", ""), "-", "")
            same_contact = or_(phone == value, phone == f"+86{value}", phone == f"86{value}")
        else:
            same_contact = func.lower(func.trim(Lead.wechat)) == value
        return self.db.scalar(
            select(Lead)
            .where(Lead.source == "sales", same_contact)
            .order_by(Lead.createdAt, Lead.leadId)
            .limit(1)
        )

    def _bind(self, kind: str, value: str | None, lead_id: str) -> None:
        if value and self.db.get(SalesContact, (kind, value)) is None:
            self.db.add(SalesContact(kind=kind, value=value, lead_id=lead_id))

    @staticmethod
    def _active_reps():
        # 旧库可能仍有保留账号。没有可用员工时，线索留待分配。
        return select(SalesRep).where(SalesRep.active, SalesRep.rep_id.not_in(DEMO_REP_IDS))

    def _round_robin(self) -> str | None:
        eligible = self.db.scalars(
            self._active_reps()
            .where(SalesRep.available)
            .order_by(SalesRep.position, SalesRep.rep_id)
        ).all()
        if not eligible:
            return None
        cursor = self.db.get(SalesCursor, 1)
        previous = (
            self.db.get(SalesRep, cursor.last_rep_id) if cursor and cursor.last_rep_id else None
        )
        chosen = eligible[0]
        if previous:
            position = (previous.position, previous.rep_id)
            chosen = next(
                (rep for rep in eligible if (rep.position, rep.rep_id) > position), chosen
            )
        if cursor:
            cursor.last_rep_id = chosen.rep_id
        else:
            self.db.add(SalesCursor(id=1, last_rep_id=chosen.rep_id))
        return chosen.rep_id

    def _assign(
        self, lead_id: str, assignee: str | None, action: str, actor: str | None = None
    ) -> None:
        assignment = self.db.get(SalesAssignment, lead_id)
        previous = assignment.rep_id if assignment else None
        if assignment:
            assignment.rep_id = assignee
        else:
            self.db.add(SalesAssignment(lead_id=lead_id, rep_id=assignee))
        self.db.add(
            SalesLeadEvent(
                lead_id=lead_id,
                action=action,
                from_rep_id=previous,
                to_rep_id=assignee,
                actor_id=actor,
            )
        )

    def capture(self, turn: ChatTurn, key: str, contact: Contact, focus: Focus) -> str:
        phone_lead = self._lookup("phone", contact.phone)
        wechat_lead = self._lookup("wechat", contact.wechat)
        conflict = (
            wechat_lead.leadId
            if phone_lead and wechat_lead and phone_lead.leadId != wechat_lead.leadId
            else None
        )
        lead = phone_lead or wechat_lead
        if lead is None:
            lead = Lead(
                leadId=new_id("lead", length=24),
                phone=contact.phone,
                wechat=contact.wechat,
                source="sales",
                status="new",
                direction=focus.direction,
                job=focus.job,
                conversationId=turn.conversationId,
            )
            self.db.add(lead)
            self._assign(lead.leadId, self._round_robin(), "created")
        elif lead.status in {"closed", "ended", "follow_up_ended"}:
            assignment = self.db.get(SalesAssignment, lead.leadId)
            rep = (
                self.db.scalar(self._active_reps().where(SalesRep.rep_id == assignment.rep_id))
                if assignment and assignment.rep_id
                else None
            )
            lead.status = "new"
            self._assign(lead.leadId, rep.rep_id if rep else None, "reopened")

        if contact.name and not lead.name and not conflict:
            lead.name = contact.name
        if contact.remark:
            lead.remark = contact.remark
        self._bind("phone", contact.phone, lead.leadId)
        if contact.phone and not lead.phone:
            lead.phone = contact.phone
        if not conflict:
            self._bind("wechat", contact.wechat, lead.leadId)
            if contact.wechat and not lead.wechat:
                lead.wechat = contact.wechat
        self.db.add(
            LeadTouch(
                conversation_id=turn.conversationId,
                client_message_id=key,
                lead_id=lead.leadId,
                direction_id=focus.directionId,
                job_id=focus.jobId,
                direction=focus.direction,
                job=focus.job,
                course_id=focus.courseId,
                remark=contact.remark,
                wechat_conflict_lead_id=conflict,
            )
        )
        return lead.leadId

    def authorized(self, lead_id: str, actor_id: str, admin: bool) -> tuple[Lead, str | None]:
        lead = self.db.get(Lead, lead_id)
        if not lead or lead.source != "sales":
            raise NotFoundError("该线索不存在")
        assignment = self.db.get(SalesAssignment, lead_id)
        assignee = assignment.rep_id if assignment else None
        if not admin and (assignee is None or assignee != actor_id):
            raise ForbiddenError("当前销售无权查看该线索")
        return lead, assignee

    def get_lead(self, lead_id: str, actor_id: str, *, admin: bool = False) -> LeadView:
        lead, assignee = self.authorized(lead_id, actor_id, admin)
        return LeadView(
            leadId=lead.leadId,
            status=lead.status,
            assigneeId=assignee,
            maskedPhone=mask_phone(lead.phone) if lead.phone else lead.phone,
            remark=redact_remark(lead.remark, lead.wechat) if lead.remark else None,
        )

    def touches(self, lead_id: str, actor_id: str, *, admin: bool = False) -> tuple[TouchView, ...]:
        self.authorized(lead_id, actor_id, admin)
        rows = self.db.scalars(
            select(LeadTouch)
            .where(LeadTouch.lead_id == lead_id)
            .order_by(LeadTouch.created_at, LeadTouch.conversation_id, LeadTouch.client_message_id)
        )
        return tuple(
            TouchView(
                conversationId=row.conversation_id,
                clientMessageId=row.client_message_id,
                directionId=row.direction_id,
                jobId=row.job_id,
                courseId=row.course_id,
                direction=row.direction,
                job=row.job,
                remark=row.remark,
                wechatConflict=row.wechat_conflict_lead_id is not None,
                createdAt=row.created_at,
            )
            for row in rows
        )

    def close(self, lead_id: str, actor_id: str, admin: bool) -> None:
        lead, assignee = self.authorized(lead_id, actor_id, admin)
        if lead.status != "closed":
            lead.status = "closed"
            self._assign(lead_id, assignee, "closed", actor_id)

    def transfer(self, lead_id: str, assignee_id: str, actor_id: str, admin: bool) -> None:
        if not admin:
            raise ForbiddenError("需要管理员权限才能转派线索")
        _, previous = self.authorized(lead_id, actor_id, admin)
        rep = self.db.scalar(self._active_reps().where(SalesRep.rep_id == assignee_id))
        if not rep:
            raise BadRequestError("所选销售当前未启用")
        if previous != assignee_id:
            self._assign(lead_id, assignee_id, "transferred", actor_id)
