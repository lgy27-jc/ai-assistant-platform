"""咨询中的确定性边界。在已核实的目录和 FAQ 内组织回答。"""

import re

from contexts.sales_assistant.application.agent import (
    Answer,
    ConsultingAgent,
    ModelCallFailed,
    Plan,
)
from contexts.sales_assistant.application.tools import ToolSession
from contexts.sales_assistant.domain.models import CourseInfo
from contexts.sales_assistant.domain.rules import course_intro, name_key

_ENROLLMENT = re.compile(
    r"报名|入学|开班|开课时间|试听|学费|收费|价格|多少钱|就业|面试|简历|退款|退费|退钱|退课|能退|发票|报销|有效期|开通学习账号|分期|就业率|薪资|月薪"
)
_STUDY = re.compile(r"自学|自己学|学习周期|脱产班|业余班|跟不上|直播|录播|零基础|什么水平")
_BROWSE_WORDS = re.compile(
    r"请问|你们|都|现在|我想|想|请|那|再|继续|还有|还|可以|能|看看|看下|查一下|了解|查询|一下|"
    r"这个方向|同一方向|同方向|二级分类|二级|哪些|什么|其他|别的|其它|下一个|课程|课|分类|选项|方向|岗位|"
    r"查看|换|看|选|列出|有|的|呢|吗|呀|吧|[?。!,]"
)
_HIDE_IN_INTRO = re.compile(
    r"课时|学时|时长|分钟|小时|售价|价格|学费|优惠价|[￥¥]|[\d一二三四五六七八九十]+\s*元"
)


def faq_intent(text: str) -> Plan | None:
    if _ENROLLMENT.search(text):
        return Plan(action="faq", intent="enrollment_faq")
    if _STUDY.search(text):
        return Plan(action="faq", intent="study_faq")
    return None


def browsing_alternatives(tools: ToolSession, question: str) -> bool:
    # 留资意向不应成为隐形的课程筛选条件，即便模型根据历史误补回原岗位。
    text = name_key(question)
    if tools.focus.direction:
        text = text.replace(name_key(tools.focus.direction), "")
    return bool(
        tools.focus.emptyInterest
        and re.search("课|分类|岗位|选项|别的|其他|其它|换|还有", text)
        and not _BROWSE_WORDS.sub("", text)
    )


def refuses_contact(text: str) -> bool:
    return bool(
        re.search(
            r"(?:不想|暂不|不愿|不用|不要|不必|拒绝|不方便|先不|暂时不|不)(?:再|给你)?"
            r"(?:留(?:资|下|电话|联系方式|手机号|微信|(?=$|[了。,!?]))|提供(?:个人资料|联系方式|手机号|微信)|登记|联系我)",
            text,
        )
    )


def default_intro(description: str | None, limit: int) -> str:
    parts = re.split(r"(?<=[。！？!?；;])|\n", description or "")
    return course_intro("".join(part for part in parts if not _HIDE_IN_INTRO.search(part)), limit)


def course_recommendation(
    tools: ToolSession,
    *,
    agent: ConsultingAgent | None = None,
    dialog: dict,
) -> Answer:
    """多门课引导查看列表，单门课仅展示可核实的简介。"""
    guide = tools.policy.course_guide
    courses = tools.courses
    if len(courses) == 1:
        course = courses[0]
        intro = default_intro(course.description, guide.intro_chars)
        if agent and intro:
            intro = _recommended_intro(agent, dialog, course, intro)
        heading = guide.found_course.format(title=course.title)
        if tools.listed_job:
            heading = guide.single_course.format(job=tools.listed_job, title=course.title)
        elif tools.active_table and tools.active_table.kind == "course":
            heading = guide.selected_course.format(title=course.title)
        answer = f"{heading}\n{intro or guide.missing_intro}"
    else:
        topic = f"「{tools.listed_job}」" if tools.listed_job else "一共"
        answer = guide.multiple_courses.format(topic=topic, count=len(courses))
    if tools.table:
        answer += f"\n{guide.course_actions}"
    return Answer(answer=answer, invited_contact=tools.can_invite_contact)


def _recommended_intro(agent: ConsultingAgent, dialog: dict, course: CourseInfo, intro: str) -> str:
    choice = {"courseId": course.courseId, "title": course.title, "intro": intro}
    try:
        suggestion = agent.recommend(
            {"question": dialog["question"], "history": dialog["history"], "choices": [choice]}
        )
    except ModelCallFailed:
        return intro
    if suggestion.courseId == course.courseId and suggestion.excerpt in re.split(
        r"(?<=[。！？!?])\s*|\n", intro
    ):
        return suggestion.excerpt
    return intro
