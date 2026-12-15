"""执行已声明的咨询动作，向模型返回可核实的业务数据。"""

from dataclasses import dataclass, field
from functools import cached_property
from math import ceil

from contexts.sales_assistant.application.agent import AgentPolicy, Plan
from contexts.sales_assistant.application.choices import choice_rows, choice_table
from contexts.sales_assistant.domain.models import (
    CatalogCourses,
    CategoryInterest,
    ChatResult,
    ChatTurn,
    ChoiceTable,
    Contact,
    CourseInfo,
    CourseTree,
    Direction,
    FaqEntry,
    Focus,
    Intent,
    Job,
)
from contexts.sales_assistant.domain.ports import Catalog, FaqSearch
from contexts.sales_assistant.domain.rules import mentioned_job, name_key, redact_contacts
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
    listed_job: str | None = None
    empty_job: str | None = None
    faq_sources: tuple[str, ...] = ()
    intent: Intent = "direction_guide"
    pending_contact: Contact | None = None
    handoff_recorded: bool = False
    handoff_available: bool = False
    support_provided: bool = False
    can_invite_contact: bool = False
    catalog_degraded: bool = False
    course_not_found: bool = False
    selection_expired: bool = False
    faq_unavailable: bool = False
    faq_missed: bool = False
    retryable: bool = False
    duration_reply: str | None = None
    faq_entries: tuple[FaqEntry, ...] = ()
    _faq_cache: dict[str, tuple[FaqEntry, ...] | None] = field(default_factory=dict)
    _tree: tuple[CourseTree, bool] | None = None

    def call(self, plan: Plan) -> dict:
        handlers = {
            "catalog": self.list_catalog,
            "choose": self.choose,
            "course_detail": self.course_detail,
            "list_courses": self.list_courses,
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

    @cached_property
    def category_hint(self) -> dict[str, str] | None:
        placement = mentioned_job(self.catalog.known_tree(), self.turn.message)
        if placement is None:
            return None
        direction, job = placement
        return {"direction": direction.name, "job": job.name}

    def browse_mentioned_job(self, plan: Plan) -> dict | None:
        """模型决定是否查课，实际查询范围由本轮问题和已核实的父子分类确定。"""
        if plan.action not in {"catalog", "list_courses", "course_detail"} or (
            plan.scope == "direction" and self.focus.directionId
        ):
            return None
        if plan.action == "course_detail":
            query = plan.course or plan.query or ""
            if not self.category_hint or query.isdecimal():
                return None
            keyword = name_key(query)
            category = name_key(self.category_hint["job"])
            if plan.detail_mode == "question" and keyword != category:
                return None
            if keyword not in category and category not in keyword:
                return None
            # 检索词含分类名和其他文字时，先核对是否点名了更具体的课程。
            if keyword not in category:
                listing = self.catalog.lookup(query)
                if listing.items or listing.degraded:
                    return {"tool": plan.action, **self._present_detail(plan, listing)}

        tree, degraded = self._load_tree()
        placement = mentioned_job(tree, self.turn.message)
        if not placement:
            return None
        return {"tool": "list_courses", **self._list_courses(*placement, degraded=degraded)}

    @property
    def active_table(self) -> ChoiceTable | None:
        """模型看到的选项和按序号执行的选项必须来自同一张有效表。"""
        table = self.table or self.option_table
        if table and table.tableId == self.focus.lastTableId:
            return table
        return None

    def _select_category(
        self, direction: Direction | None = None, job: Job | None = None, *, keep_menu: bool = False
    ) -> None:
        # 没有新表时，序号仍指向访客实际看到的同级选项，不能按最新目录重新编号。
        menu = self.option_table if keep_menu else None
        parent_id = direction.id if direction else None
        kind = "job" if direction else "direction"
        if menu and (menu.kind != kind or menu.directionId != parent_id):
            menu = None
        self.table = None
        self.courses = ()
        self.can_invite_contact = False
        self.course_not_found = False
        self.focus = self.focus.model_copy(
            update={
                "directionId": parent_id,
                "direction": direction.name if direction else None,
                "jobId": job.id if job else None,
                # 返回同一方向的菜单时保留意向。切换方向、具体岗位或直查课程时清除。
                "emptyInterest": (
                    self.focus.emptyInterest
                    if not job and parent_id and self.focus.directionId == parent_id
                    else None
                ),
                "job": job.name if job else None,
                "courseId": None,
                "courseTitle": None,
                "lastTableId": menu.tableId if menu else None,
            }
        )

    def _no_course_match(self) -> None:
        self.courses = ()
        self.table = None
        self.course_not_found = True
        self.handoff_available = True
        self.can_invite_contact = self._contact_allowed()
        self.remember_question()

    def decline_contact(self) -> None:
        self.focus = self.focus.model_copy(update={"declinedContact": True})
        self.can_invite_contact = False
        self.contact = None
        self.pending_contact = None

    def remember_question(self) -> None:
        question = redact_contacts(self.turn.message)
        if question not in self.focus.unresolved:
            self.focus = self.focus.model_copy(
                update={"unresolved": (*self.focus.unresolved[-4:], question)}
            )

    def finish(self, *, invited_contact: bool) -> None:
        # 只把本轮实际发出的邀请用于下一条直接回复。历史邀约只负责控制重复提示。
        self.focus = self.focus.model_copy(
            update={"awaitingContact": invited_contact and not self.pending_contact}
        )
        if self.pending_contact:
            self.focus = self.focus.model_copy(update={"contactCaptured": True})
        elif invited_contact and len(self.courses) == 1 and not self.table:
            invited = (*self.focus.invitedCourseIds, self.courses[0].courseId)
            self.focus = self.focus.model_copy(update={"invitedCourseIds": invited})
        elif invited_contact:
            self.focus = self.focus.model_copy(
                update={"invitedJobId": self.focus.for_contact().jobId}
            )
        if self.handoff_recorded and not self.focus.unresolved:
            self.remember_question()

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

    def offer_directions(self) -> dict:
        """附上当前目录选项，等访客真正选择后再改变原来的意向。"""
        tree, degraded = self._load_tree()
        table = choice_table("direction", ((d.id, d.name, None) for d in tree.directions))
        if not table:
            # 方向表是咨询答复的补充。目录为空时仍然可以回答已核实的 FAQ。
            self.handoff_available = True
            return {"status": "no_options", "degraded": degraded, "table": None}
        return self._publish_table(table, degraded=degraded)

    def list_catalog(self, plan: Plan) -> dict:
        tree, degraded = self._load_tree()
        self.catalog_degraded = degraded
        self.intent = "direction_guide"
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
                    self._select_category()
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
                self._select_category()
                self._no_course_match()
                return {"status": "direction_not_found", "degraded": degraded}
            return self._list_jobs(match, degraded=degraded)
        self._select_category()
        menu = self.offer_directions()
        if not self.table:
            self._no_course_match()
        return menu

    def _list_jobs(self, direction: Direction, *, degraded: bool) -> dict:
        self.intent = "direction_guide"
        if not direction.jobs:
            self.handoff_available = True
            self._select_category(keep_menu=True)
            return {
                "status": "category_unavailable" if degraded else "empty_direction",
                "direction": direction.name,
                "degraded": degraded,
            }
        self._select_category(direction)
        return self._publish_table(
            choice_table(
                "job", ((j.id, j.name, None) for j in direction.jobs), direction_id=direction.id
            ),
            degraded=degraded,
        )

    def _list_courses(self, direction: Direction, job: Job, *, degraded: bool) -> dict:
        listing = self.catalog.courses(direction, job, use_local=degraded)
        self.catalog_degraded = listing.degraded or degraded
        # 仅已核实的空结果退回父方向。目录故障保留当前分类以便重试。
        active_job = job if listing.items or self.catalog_degraded else None
        self._select_category(direction, active_job, keep_menu=True)
        if listing.items:
            return self._present(listing, degraded=degraded, listed_job=job.name)

        self.intent = "course_intro"
        # 回执仍标明本轮查询的分类。
        self.empty_job = job.name
        self.handoff_available = True
        if not self.catalog_degraded:
            interest = CategoryInterest(directionId=direction.id, jobId=job.id, job=job.name)
            self.focus = self.focus.model_copy(update={"emptyInterest": interest})
            self.can_invite_contact = self._contact_allowed() and self.focus.invitedJobId != job.id
        status = "category_unavailable" if self.catalog_degraded else "empty_category"
        return {"status": status, "job": job.name, "degraded": self.catalog_degraded, "courses": []}

    def list_courses(self, plan: Plan) -> dict:
        if plan.scope == "all":
            self._select_category()
            return self._present(self.catalog.lookup(None))

        parent, child = plan.direction, plan.job
        if not parent and not child and not self.focus.emptyInterest:
            parent, child = self.turn.direction, self.turn.job
        if plan.scope == "direction":
            child = None
        if parent or child:
            return self.list_catalog(Plan(action="catalog", direction=parent, job=child))
        # 按当前目录重新校验会话中的选择。分类下架后退回仍然有效的上一级。
        tree, degraded = self._load_tree()
        direction = tree.direction(self.focus.directionId)
        if direction is None:
            return self.list_catalog(Plan(action="catalog"))
        job = next((job for job in direction.jobs if job.id == self.focus.jobId), None)
        if plan.scope == "direction" or job is None:
            return self._list_jobs(direction, degraded=degraded)
        return self._list_courses(direction, job, degraded=degraded)

    def _present(
        self,
        listing: CatalogCourses,
        *,
        degraded: bool = False,
        search: bool = False,
        listed_job: str | None = None,
    ) -> dict:
        # 本轮按分类查出的课程和从多门候选中选中的一门课需要区分。
        self.listed_job = listed_job
        self.catalog_degraded = listing.degraded or degraded
        self.intent = "course_intro"
        if not listing.items:
            self._no_course_match()
            return {
                "status": "course_not_found" if search else "courses_not_found",
                "degraded": self.catalog_degraded,
                "courses": [],
            }
        self.course_not_found = False
        self.courses = listing.items
        self.can_invite_contact = self._should_invite()
        self.handoff_available |= self.catalog_degraded
        # 分类只有一门课时也要提供可选行。展示推荐本身不代表客户选了这门课。
        if len(listing.items) == 1 and not listed_job:
            course = listing.items[0]
            self.table = None
            self.focus = self.focus.model_copy(
                update={"courseId": course.courseId, "courseTitle": course.title}
            )
            return {
                "status": "found",
                "course": course.model_dump(mode="json"),
                "degraded": self.catalog_degraded,
            }
        self.table = choice_table(
            "course",
            ((c.courseId, c.title, None) for c in listing.items),
            direction_id=self.focus.directionId,
            job_id=self.focus.jobId,
        )
        if self.table:
            self.focus = self.focus.model_copy(update={"lastTableId": self.table.tableId})
        return {
            "status": "ambiguous_course" if search else "found",
            "degraded": self.catalog_degraded,
            "table": self.table.model_dump(mode="json") if self.table else None,
        }

    def choose(self, plan: Plan) -> dict:
        table = self.option_table if self.turn.selection else self.active_table
        if table is None:
            self.selection_expired = self.turn.selection is not None
            return {"status": "selection_expired" if self.selection_expired else "no_option_table"}
        selection_id = self.turn.selection.itemId if self.turn.selection else plan.item_id
        matches = choice_rows(table, item_id=selection_id, number=plan.number, name=plan.query)
        if len(matches) != 1:
            self.selection_expired = self.turn.selection is not None
            return {
                "status": "ambiguous_option" if matches else "invalid_option",
                "options": [row.model_dump(mode="json") for row in matches or table.rows],
            }
        row = matches[0]
        if table.kind == "course":
            listing = self.catalog.lookup(row.itemId, by_id=True)
            self.catalog_degraded = listing.degraded
            if len(listing.items) == 1 and listing.items[0].courseId == row.itemId:
                if (table.directionId, table.jobId) != (self.focus.directionId, self.focus.jobId):
                    self._select_category()
                self.focus = self.focus.model_copy(update={"lastTableId": table.tableId})
                return self._present(listing)
            if not listing.degraded and self.focus.courseId == row.itemId:
                self._select_category()
        else:
            tree, degraded = self._load_tree()
            if table.kind == "direction":
                direction = tree.direction(row.itemId)
                if direction:
                    return self._list_jobs(direction, degraded=degraded)
            elif table.kind == "job":
                direction = tree.direction(table.directionId)
                if direction:
                    job = next((j for j in direction.jobs if j.id == row.itemId), None)
                    if job:
                        return self._list_courses(direction, job, degraded=degraded)
        self.selection_expired = True
        self.handoff_available |= self.catalog_degraded
        return {"status": "selection_expired", "degraded": self.catalog_degraded}

    def _contact_allowed(self) -> bool:
        return not (
            self.catalog_degraded
            or self.focus.declinedContact
            or self.focus.contactCaptured
            or self.pending_contact
        )

    def _should_invite(self) -> bool:
        if not self._contact_allowed():
            return False
        # 直查课程不继承原分类，只有已经明确二级方向时才主动邀约。
        if not self.focus.jobId:
            return False
        if len(self.courses) == 1 and not self.listed_job:
            return self.courses[0].courseId not in self.focus.invitedCourseIds
        return bool(self.focus.jobId and self.focus.invitedJobId != self.focus.jobId)

    def course_detail(self, plan: Plan) -> dict:
        request = plan.course or plan.query
        key = request or self.focus.courseId or self.focus.courseTitle
        table = self.active_table
        if not key and table and table.kind == "course" and len(table.rows) == 1:
            # 唯一候选可直接追问课时，展示列表本身不触发意向登记。
            key = table.rows[0].itemId
            listing = self.catalog.lookup(key, by_id=True)
            if len(listing.items) == 1 and listing.items[0].courseId == key:
                result = self._present(listing)
                result["detail_mode"] = plan.detail_mode or "question"
                return result
            self._no_course_match()
            return {"status": "course_not_found"}
        if not key:
            return {"status": "course_required"}
        listing = self.catalog.lookup(key, by_id=key == self.focus.courseId)
        return self._present_detail(plan, listing)

    def _present_detail(self, plan: Plan, listing: CatalogCourses) -> dict:
        # 新课、重名和查无结果都不能继承之前的方向、邀约和留资归属。
        if len(listing.items) != 1 or listing.items[0].courseId != self.focus.courseId:
            self._select_category()
        result = self._present(listing, search=True)
        result["detail_mode"] = plan.detail_mode or (
            "intro" if plan.course or plan.query else "question"
        )
        return result

    def duration(self, plan: Plan) -> dict:
        found = self.course_detail(plan)
        if found["status"] != "found":
            return found
        self.can_invite_contact = False
        duration = self.courses[0].durationMinutes
        if not duration or duration < 0:
            self.duration_reply = "抱歉，我暂时还没查到这门课的准确时长。"
            return {**found, "status": "duration_unavailable"}
        self.duration_reply = f"这门课一共 {duration} 分钟。"
        hours, minutes = divmod(duration, 60)
        found.update(
            {"course_minutes": duration, "full_hours": hours, "remaining_minutes": minutes}
        )
        if plan.duration_mode == "study_days":
            daily = plan.daily_minutes
            if daily is None:
                self.duration_reply = "您每天大概能学多少分钟呢？我帮您估算一下。"
                return {**found, "status": "daily_time_required"}
            self.duration_reply = f"按您每天看 {daily} 分钟来算，预计 {ceil(duration / daily)} 天能看完。这个估算不含额外练习时间哦。"
            found.update(
                {
                    "daily_minutes": daily,
                    "estimated_days": ceil(duration / daily),
                    "estimate_basis": "course_viewing_time",
                }
            )
        return found

    def faq_lookup(self, query: str) -> tuple[FaqEntry, ...]:
        """本轮相同查询只检索一次。预查不改变选课位置、引用或待解决问题。"""
        if query not in self._faq_cache:
            try:
                self._faq_cache[query] = self.faq.search(query)
            except ExternalServiceError:
                self._faq_cache[query] = None
        result = self._faq_cache[query]
        if result is None:
            raise ExternalServiceError()
        return result

    @cached_property
    def faq_question(self) -> str:
        # 分类名称中的「基础」等字样不能把报名、录播等问题引向零基础 FAQ。
        question = redact_contacts(self.turn.message)
        if self.category_hint:
            for label in self.category_hint.values():
                question = question.replace(label, "")
        if self.focus.courseTitle:
            question = question.replace(self.focus.courseTitle, "")
        return question.strip() or redact_contacts(self.turn.message)

    def cite_faq(self, entries: tuple[FaqEntry, ...]) -> None:
        self.faq_entries = entries
        self.faq_sources = tuple(
            f"{entry.title} · {entry.question} ({entry.version})" for entry in entries
        )

    def _changed_job(self) -> bool:
        hint = self.category_hint
        saved = self.focus.for_contact()
        return bool(hint and (hint["direction"], hint["job"]) != (saved.direction, saved.job))

    def search_faq(self, plan: Plan) -> dict:
        self.intent = "enrollment_faq" if plan.intent == "enrollment_faq" else "study_faq"
        query = redact_contacts(plan.query) if plan.query else self.faq_question
        try:
            entries = self.faq_lookup(query)
        except ExternalServiceError:
            self.faq_entries = ()
            self.faq_unavailable = True
            self.faq_sources = ()
            self.handoff_available = True
            self.remember_question()
            return {"status": "faq_unavailable"}
        self.faq_unavailable = False
        self.cite_faq(entries)
        self.faq_missed = not entries
        # 问「Java基础怎么报名」也表达了二级意向。仅在明确换选时更新，
        # 对原空分类的追问不能把浏览位置切回空列表。
        if self._changed_job():
            tree, _ = self._load_tree()
            placement = mentioned_job(tree, self.turn.message)
            if placement:
                self._select_category(*placement, keep_menu=True)
                self.can_invite_contact = self._should_invite()
        if not entries:
            self.handoff_available = True
            job_id = self.focus.for_contact().jobId
            self.can_invite_contact = self._contact_allowed() and bool(
                job_id and job_id != self.focus.invitedJobId
            )
            self.remember_question()
        elif self.focus.unresolved:
            question = redact_contacts(self.turn.message)
            remaining = tuple(item for item in self.focus.unresolved if item != question)
            self.focus = self.focus.model_copy(update={"unresolved": remaining})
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
        # 同一条消息既改选又留资时，按本轮已核实的岗位记录，避免沿用上一轮的空分类。
        if self.category_hint and self._changed_job():
            self.list_catalog(Plan(action="catalog", **self.category_hint))
        self.pending_contact = self.contact
        self.can_invite_contact = False
        return {"status": "ready_to_commit", "publish_after_commit": True}

    def human_support(self, _plan: Plan) -> dict:
        self.handoff_available = True
        self.support_provided = True
        # 只把渠道状态告诉模型，号码由服务端写入最终回复。
        return {
            "status": "contact_available" if self.policy.support_phone else "contact_unavailable"
        }

    def employment(self, _plan: Plan) -> dict:
        # 兼容仍使用 employment 动作的旧模型，统一按已发布 FAQ 核实。
        return self.search_faq(Plan(action="faq", query="包就业吗？", intent="enrollment_faq"))

    def result(self, answer: str) -> ChatResult:
        return ChatResult(
            conversationId=self.turn.conversationId,
            intent="lead_capture" if self.pending_contact else self.intent,
            direction=self.focus.direction,
            job=self.empty_job
            or (self.focus.for_contact().job if self.pending_contact else self.focus.job),
            courses=self.courses,
            answer=answer,
            table=self.table,
            handoffAvailable=self.handoff_available or self.catalog_degraded,
            continueTableId=self.focus.lastTableId
            if not self.table
            and (
                self.focus.emptyInterest
                or (
                    self.focus.courseId and self.active_table and self.active_table.kind == "course"
                )
            )
            else None,
            canLeaveContact=self.can_invite_contact
            and not self.pending_contact
            and not self.handoff_recorded,
            retryable=bool(
                (self.retryable or self.faq_unavailable or self.catalog_degraded)
                and not self.pending_contact
                and not self.handoff_recorded
            ),
            handoffRecorded=self.handoff_recorded,
            faqSources=self.faq_sources,
        )
