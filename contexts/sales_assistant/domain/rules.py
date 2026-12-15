"""联系方式脱敏及已核实名称的规范化。"""

import re
import unicodedata

from contexts.sales_assistant.domain.models import Contact, CourseTree, Direction, Job

CONTACT_EXAMPLE_PHONE = "17700000000"
_SALUTATION = re.compile(
    r"^(?:我姓|姓氏\s*:?\s*)?([\u4e00-\u9fff]{1,2}(?:先生|女士)|[\u4e00-\u9fff])"
    r"(?:\s*[,、]\s*|\s+)(?=手机|电话|微信|wechat|weixin|wx|\+?\d)",
    re.I,
)
_PHONE = re.compile(r"(?<![\d\w])(?:\+?86[ -]?)?(1[3-9]\d[ -]?\d{4}[ -]?\d{4})(?!\d)", re.ASCII)
_WECHAT = re.compile(
    r"(?:微信(?:号)?|wechat|weixin|wx)\s*(?:是|为|[:：])?\s*([A-Za-z][\w-]{5,19})(?![\w-])",
    re.I | re.ASCII,
)
_HUMAN_REQUEST = re.compile(
    r"(?<!不)(?:转(?:接)?(?:到|给)?|联系|找|接通|需要|想要|安排)(?:一位|一个)?(?:人工|真人)"
    r"|(?:人工|真人)(?:客服|顾问|服务)?(?:的)?(?:电话|号码|联系方式)"
    r"|(?:人工|真人)(?:客服|顾问|服务)?(?:怎么|怎样|如何)(?:联系|接通)"
)
_HUMAN_DECLINE = re.compile(r"(?:不想|不用|不必|不要|无需|别)(?:再)?$")
_REGISTRATION_CONFIRMATION = re.compile(
    r"(?:已(?:经)?|刚刚|成功)(?:帮您|为您|替您)?(?:成功)?(?:登记|记录|保存|录入|提交)(?!后)"
    r"|(?:登记|记录|保存|录入)(?:好[了啦]|成功|完成|完毕)[了啦哦]?$"
    r"|(?:已经?|刚刚|帮您|为您|替您)完成了?(?:联系方式的?)?(?:登记|记录|保存|录入)"
)
_REGISTRATION_CONDITION = re.compile(r"^(?:如果|若|假如|假设|请确认|我想确认|是否|您可以确认)")
_UNSUITABLE_CONTACT = re.compile(
    r"示例|举例|例如|比如|引用|第三方|别人|他人|不是我的|(?:他|她|朋友|同事|老师|家人|同学|客服|顾问)的?"
    r"(?:手机|电话|联系|号码|微信)|(?:不想|不要|不用|不必|无需|别|拒绝|不)(?:再)?(?:帮我)?(?:留|登记|记录|联系|保存|提交)"
)


def clean_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def name_key(value: str) -> str:
    return "".join(clean_text(value).casefold().split())


def _mentions(text: str, name: str) -> bool:
    key = name_key(name)
    if not key or key not in text:
        return False
    # 英文或数字名称不能截取另一个单词的前缀或后缀。
    left = r"(?<![a-z0-9])" if key[0].isascii() and key[0].isalnum() else ""
    right = r"(?![a-z0-9])" if key[-1].isascii() and key[-1].isalnum() else ""
    return re.search(left + re.escape(key) + right, text) is not None


def mentioned_job(tree: CourseTree, question: str) -> tuple[Direction, Job] | None:
    """仅在本轮明确点名唯一分类时限定范围。同名分类需要父方向消歧。"""
    text = name_key(question)
    parents = [d for d in tree.directions if _mentions(text, d.name)]
    matches = [
        (direction, job)
        for direction in parents or tree.directions
        for job in direction.jobs
        if _mentions(text, job.name)
    ]
    return matches[0] if len(matches) == 1 else None


def course_intro(description: str | None, limit: int) -> str:
    """仅摘取已核实的简介。长文优先保留完整开头，余量足够时补上结尾的总结。"""
    text = " ".join((description or "").split())
    if confirms_registration(text):
        return ""
    if contact_from(text):
        text = redact_contacts(text)
    if len(text) <= limit:
        return text
    ends = [m.end() for m in re.finditer(r"[。！？!?]|\.(?=\s|$)", text)]
    head = max((end for end in ends if end <= limit), default=0)
    if not head:
        return text[: limit - 1].rstrip() + "…"
    # 中间的长段落不截在半句话上。
    for end in ends:
        if head < end < len(text) and head + 1 + len(text) - end <= limit:
            return text[:head] + "\n" + text[end:].lstrip()
    return text[:head]


def contact_from(value: str) -> Contact | None:
    text = clean_text(value)
    phone = _PHONE.search(text)
    wechat = _WECHAT.search(text)
    if phone is None and wechat is None:
        return None
    return Contact(
        phone=re.sub(r"\D", "", phone[1]) if phone else None,
        wechat=wechat[1].lower() if wechat else None,
    )


def registration_contact(value: str) -> Contact | None:
    """只接受无歧义的联系方式。脱敏和回复检查仍覆盖全部候选。"""
    text = clean_text(value)
    if _UNSUITABLE_CONTACT.search(text):
        return None
    phones = {re.sub(r"\D", "", match[1]) for match in _PHONE.finditer(text)}
    wechats = {match[1].lower() for match in _WECHAT.finditer(text)}
    if CONTACT_EXAMPLE_PHONE in phones or len(phones) > 1 or len(wechats) > 1:
        return None
    if not (phones or wechats):
        return None
    salutation = _SALUTATION.match(text)
    return Contact(
        name=salutation[1] if salutation else None,
        phone=next(iter(phones), None),
        wechat=next(iter(wechats), None),
    )


def redact_contacts(value: str) -> str:
    text = clean_text(value)
    if _PHONE.search(text) or _WECHAT.search(text):
        text = _SALUTATION.sub("[称呼已隐藏],", text)
    text = _WECHAT.sub("微信[已隐藏]", text)
    return _PHONE.sub("[手机号已隐藏]", text)


def requests_human_support(value: str) -> bool:
    text = clean_text(value)
    return any(
        not _HUMAN_DECLINE.search(text[: match.start()]) for match in _HUMAN_REQUEST.finditer(text)
    )


def confirms_registration(value: str) -> bool:
    return any(
        _REGISTRATION_CONFIRMATION.search(clause.strip())
        and not _REGISTRATION_CONDITION.match(clause.strip())
        for clause in re.split(r"[，,。！!？?；;\n]", clean_text(value))
    )
