"""执行已声明的咨询动作，向模型返回可核实的业务数据。"""

from dataclasses import dataclass
from math import ceil

from contexts.sales_assistant.application.agent import AgentPolicy, Plan
from contexts.sales_assistant.application.choices import choice_rows, choice_table
from contexts.sales_assistant.domain.models import (
    CatalogCourses,
    ChatResult,
    ChatTurn,
    ChoiceTable,
    Contact,
    CourseInfo,
    CourseTree,
    Direction,
    Focus,
    Intent,
    Job,
)
from contexts.sales_assistant.domain.ports import Catalog, FaqSearch
from contexts.sales_assistant.domain.rules import name_key, redact_contacts
from shared.common.exception import ExternalServiceError


def _matches(value: str | None, item_id: str, name: str) -> bool:
    return bool(value) and name_key(value) in (name_key(item_id), name_key(name))


@dataclass
class ToolSession:
    """单轮暂存的工具执行结果，数据库写操作由应用服务统一提交。"""

    turn: ChatTurn
    focus: Focus
    catalog: Catalog
    faq: FaqSearch
    policy: AgentPolicy
    option_table: ChoiceTable | None
    contact: Contact | None
    table: ChoiceTable | None = None
    courses: tuple[CourseInfo, ...] = ()
    faq_sources: tuple[str, ...] = ()
    intent: Intent = "direction_guide"
    pending_contact: Contact | None = None
    handoff_recorded: bool = False
    handoff_available: bool = False
    support_provided: bool = False
    can_invite_contact: bool = False
    catalog_degraded: bool = False
    course_not_found: bool = False
    _tree: tuple[CourseTree, bool] | None = None

    def call(self, plan: Plan) -> dict:
        handlers = {
            "catalog": self.list_catalog,
            "choose": self.choose,
            "course_detail": self.course_detail,
            "duration": self.duration,
            "faq": self.search_faq,
            "capture_lead": self.prepare_lead,
            "human": self.human_support,
            "employment": self.employment,
        }
        return {"tool": plan.action, **handlers[plan.action](plan)}

    def _load_tree(self) -> tuple[CourseTree, bool]:
        if self._tree is None:
            self._tree = self.catalog.load_tree()
            self.catalog_degraded |= self._tree[1]
        return self._tree

    def _courses(self, direction: Direction, job: Job, *, tree_degraded: bool) -> CatalogCourses:
        listing = self.catalog.courses(direction, job, use_local=tree_degraded)
        self.catalog_degraded |= listing.degraded
        return listing

    def _no_course_match(self) -> None:
        focus_update: dict[str, str | None] = {"courseId": None, "courseTitle": None}
        if self.table and self.focus.lastTableId == self.table.tableId:
            focus_update["lastTableId"] = self.option_table.tableId if self.option_table else None
        self.focus = self.focus.model_copy(update=focus_update)
        self.courses = ()
        self.table = None
        self.course_not_found = True
        self.handoff_available = True
        self.can_invite_contact = not self.focus.declinedContact and self.pending_contact is None

    def _publish_table(self, table: ChoiceTable | None, *, degraded: bool) -> dict:
        self.table = table
        if table:
            self.course_not_found = False
            self.courses = ()
            self.can_invite_contact = False
            self.focus = self.focus.model_copy(update={"lastTableId": table.tableId})
        else:
            self._no_course_match()
        self.handoff_available |= degraded or table is None
        return {
            "status": "found" if table else "no_options",
            "degraded": degraded,
            "table": table.model_dump(mode="json") if table else None,
        }

    def list_catalog(self, plan: Plan) -> dict:
        tree, degraded = self._load_tree()
        parent = plan.direction
        job = plan.job
        if job:
            placements = [
                (direction, entry)
                for direction in tree.directions
                if not parent or _matches(parent, direction.id, direction.name)
                for entry in direction.jobs
                if _matches(job, entry.id, entry.name)
            ]
            if len(placements) != 1:
                if not placements:
                    self._no_course_match()
                return {
                    "status": "ambiguous_job" if placements else "job_not_found",
                    "degraded": degraded,
                }
            return self._list_courses(*placements[0], degraded=degraded)
        if parent:
            match = next(
                (
                    direction
                    for direction in tree.directions
                    if _matches(parent, direction.id, direction.name)
                ),
                None,
            )
            if match is None:
                self._no_course_match()
                return {"status": "direction_not_found", "degraded": degraded}
            return self._list_jobs(match, degraded=degraded)
        return self._publish_table(
            choice_table("direction", ((d.id, d.name, None) for d in tree.directions)),
            degraded=degraded,
        )

    def _list_jobs(self, direction: Direction, *, degraded: bool) -> dict:
        self.focus = self.focus.model_copy(
            update={
                "directionId": direction.id,
                "direction": direction.name,
                "jobId": None,
                "job": None,
                "courseId": None,
                "courseTitle": None,
                "lastTableId": None,
            }
        )
        self.intent = "direction_guide"
        self.can_invite_contact = False
        self.courses = ()
        return self._publish_table(
            choice_table(
                "job", ((j.id, j.name, None) for j in direction.jobs), direction_id=direction.id
            ),
            degraded=degraded,
        )

    def _list_courses(self, direction: Direction, job: Job, *, degraded: bool) -> dict:
        listing = self._courses(direction, job, tree_degraded=degraded)
        self.focus = self.focus.model_copy(
            update={
                "directionId": direction.id,
                "direction": direction.name,
                "jobId": job.id,
                "job": job.name,
                "courseId": None,
                "courseTitle": None,
                "lastTableId": None,
            }
        )
        self.intent = "course_intro"
        if not listing.items:
            self._no_course_match()
            return {"status": "courses_not_found", "degraded": self.catalog_degraded, "courses": []}

        self.course_not_found = False
        self.courses = listing.items
        self.can_invite_contact = self._should_invite()
        if len(listing.items) == 1:
            self._focus_course(listing.items[0])
        table = (
            choice_table(
                "course",
                ((c.courseId, c.title, c.description) for c in listing.items),
                direction_id=direction.id,
                job_id=job.id,
            )
            if len(listing.items) > 1
            else None
        )
        self.table = table
        if table:
            self.focus = self.focus.model_copy(update={"lastTableId": table.tableId})
        self.handoff_available |= self.catalog_degraded
        return {
            "status": "found",
            "degraded": self.catalog_degraded,
            "courses": [course.model_dump(mode="json") for course in listing.items],
            "table": table.model_dump(mode="json") if table else None,
        }

    def choose(self, plan: Plan) -> dict:
        table = self.option_table if self.turn.selection else self.table or self.option_table
        if table is None:
            return {"status": "selection_expired" if self.turn.selection else "no_option_table"}
        selection_id = self.turn.selection.itemId if self.turn.selection else plan.item_id
        matches = choice_rows(table, item_id=selection_id, number=plan.number, name=plan.query)
        if len(matches) != 1:
            return {
                "status": "ambiguous_option" if matches else "invalid_option",
                "options": [row.model_dump(mode="json") for row in matches or table.rows],
            }
        row = matches[0]
        tree, degraded = self._load_tree()
        if table.kind == "direction":
            direction = tree.direction(row.itemId)
            if direction:
                return self._list_jobs(direction, degraded=degraded)
        elif table.kind == "job":
            placement = tree.job(row.itemId)
            if placement and placement[0].id == table.directionId:
                return self._list_courses(*placement, degraded=degraded)
        elif table.kind == "course":
            placement = tree.job(table.jobId)
            if placement and placement[0].id == table.directionId:
                listing = self._courses(*placement, tree_degraded=degraded)
                match = next(
                    (course for course in listing.items if course.courseId == row.itemId), None
                )
                if match:
                    direction, job = placement
                    self.focus = self.focus.model_copy(
                        update={
                            "directionId": direction.id,
                            "direction": direction.name,
                            "jobId": job.id,
                            "job": job.name,
                            "lastTableId": table.tableId,
                        }
                    )
                    return self._show_course(match)
        return {"status": "selection_expired", "degraded": self.catalog_degraded}

    def _focus_course(self, course: CourseInfo) -> None:
        self.focus = self.focus.model_copy(
            update={"courseId": course.courseId, "courseTitle": course.title}
        )

    def _should_invite(self) -> bool:
        return bool(
            self.focus.jobId
            and self.focus.invitedJobId != self.focus.jobId
            and not self.focus.declinedContact
            and not self.pending_contact
        )

    def _show_course(self, course: CourseInfo) -> dict:
        self.intent = "course_intro"
        self.course_not_found = False
        self.courses = (course,)
        self.table = None
        self._focus_course(course)
        self.can_invite_contact = self._should_invite()
        self.handoff_available |= self.catalog_degraded
        return {
            "status": "found",
            "course": course.model_dump(mode="json"),
            "degraded": self.catalog_degraded,
        }

    def _find_courses(self, request: str | None) -> tuple[CourseInfo, ...]:
        key = request or self.focus.courseId or self.focus.courseTitle
        if not key:
            return ()
        current = tuple(c for c in self.courses if _matches(key, c.courseId, c.title))
        if current:
            return current
        if self.focus.jobId:
            tree, degraded = self._load_tree()
            placement = tree.job(self.focus.jobId)
            if placement:
                listing = self._courses(*placement, tree_degraded=degraded)
                scoped = tuple(c for c in listing.items if _matches(key, c.courseId, c.title))
                if scoped or listing.degraded:
                    return scoped
            elif degraded:
                return ()
        return self.catalog.lookup(key)

    def course_detail(self, plan: Plan) -> dict:
        request = plan.course or plan.query
        if not (request or self.focus.courseId or self.focus.courseTitle):
            return {"status": "course_required"}
        courses = self._find_courses(request)
        if len(courses) != 1:
            if not courses:
                self._no_course_match()
            return {
                "status": "ambiguous_course" if courses else "course_not_found",
                "degraded": self.catalog_degraded,
                "candidates": [item.title for item in courses],
            }
        return self._show_course(courses[0])

    def duration(self, plan: Plan) -> dict:
        found = self.course_detail(plan)
        if found["status"] != "found":
            return found
        duration = self.courses[0].durationMinutes
        if not duration or duration < 0:
            return {**found, "status": "duration_unavailable"}
        hours, minutes = divmod(duration, 60)
        found.update(
            {"course_minutes": duration, "full_hours": hours, "remaining_minutes": minutes}
        )
        if plan.duration_mode == "study_days":
            daily = plan.daily_minutes
            if daily is None:
                return {**found, "status": "daily_time_required"}
            found.update(
                {
                    "daily_minutes": daily,
                    "estimated_days": ceil(duration / daily),
                    "estimate_basis": "course_viewing_time",
                }
            )
        return found

    def search_faq(self, plan: Plan) -> dict:
        self.intent = "enrollment_faq" if plan.intent == "enrollment_faq" else "study_faq"
        query = redact_contacts(plan.query or self.turn.message)
        try:
            entries = self.faq.search(query)
        except ExternalServiceError:
            self.handoff_available = True
            return {"status": "faq_unavailable"}
        self.faq_sources = tuple(
            f"{entry.title} · {entry.question} ({entry.version})" for entry in entries
        )
        if not entries:
            self.handoff_available = True
        return {
            "status": "found" if entries else "no_evidence",
            "entries": [
                {
                    "question": redact_contacts(entry.question),
                    "answer": redact_contacts(entry.answer),
                    "title": entry.title,
                }
                for entry in entries
            ],
        }

    def prepare_lead(self, _plan: Plan) -> dict:
        if self.contact is None:
            return {"status": "contact_required"}
        self.pending_contact = self.contact
        self.intent = "lead_capture"
        self.can_invite_contact = False
        return {"status": "ready_to_commit", "publish_after_commit": True}

    def human_support(self, _plan: Plan) -> dict:
        self.handoff_available = True
        self.support_provided = True
        return {"status": "contact_available", "support_phone": self.policy.support_phone}

    def employment(self, _plan: Plan) -> dict:
        self.intent = "study_faq"
        return {
            "status": "policy_found",
            "employment_guaranteed": self.policy.employment_guaranteed,
            "platform_role": self.policy.platform_role,
        }

    def result(self, answer: str) -> ChatResult:
        return ChatResult(
            conversationId=self.turn.conversationId,
            intent="lead_capture" if self.pending_contact else self.intent,
            direction=self.focus.direction,
            job=self.focus.job,
            courses=self.courses,
            answer=answer,
            table=self.table,
            handoffAvailable=self.handoff_available or self.catalog_degraded,
            handoffRecorded=self.handoff_recorded,
            faqSources=self.faq_sources,
        )
