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
    r"|(?<!不)(?:联系|找)(?:一位|一个)?(?:课程)?顾问"
    r"|(?:客服|(?:课程)?顾问)(?:的)?(?:电话|号码|联系方式)"
    r"|(?:人工|真人)(?:客服|顾问|服务)?(?:怎么|怎样|如何)(?:联系|接通)"
)
_HUMAN_DECLINE = re.compile(r"(?:不想|不愿|不用|不必|不要|不需要|无需|别)(?:再)?(?:帮我)?$")
_LEGACY_ADVISOR_LINE = re.compile(r"顾问的(?:演示|示例)号码(?:是|为)\s*\d+。?")
_REGISTRATION_CONFIRMATION = re.compile(
    r"(?:已(?:经)?|刚刚|成功)(?:帮您|为您|替您)?(?:成功)?(?:登记|记录|保存|录入|提交)(?!后)"
    r"|(?:登记|记录|保存|录入)(?:好[了啦]|成功|完成|完毕)[了啦哦]?$"
    r"|(?:已经?|刚刚|帮您|为您|替您)完成了?(?:联系方式的?)?(?:登记|记录|保存|录入)"
)
_REGISTRATION_CONDITION = re.compile(r"^(?:如果|若|假如|假设|请确认|我想确认|是否|您可以确认)")
_UNSUITABLE_CONTACT = re.compile(
    r"示例|举例|例如|比如|引用|第三方|别人|他人|不是我的|(?:他|她|朋友|同事|老师|家人|同学|客服|顾问)的?"
    r"(?:手机|电话|联系方式|号码|微信)|(?:不想|不要|不用|不必|无需|别|拒绝|不)(?:再)?(?:帮我|给我|为我)?(?:留|登记|记录|联系|保存|提交)"
)
_REMARK_LABEL = re.compile(r"(?:备注|联系偏好|联系时间|回电时间|回访时间)\s*(?:为|是|:)?\s*")
_CALLBACK = re.compile(
    r"联系我|回电|回访|回拨|致电|来电|打(?:个)?电话|接(?:听)?电话|接听|"
    r"(?:只|优先|请|尽量|最好)(?:用|发|加|通过)?(?:微信|短信)|(?:微信|短信)(?:沟通|联系)"
)
_EXPLICIT_REQUEST = re.compile(
    r"(?:请|麻烦|帮我|希望|我要|我想|需要|同意)(?:您|你|帮我|为我|给我|顾问|老师|客服)*"
    r"(?:登记|留资|记录)"
    r"|(?:请|麻烦|希望|需要)[^,。;!?]{0,20}(?:联系我|给我打电话|致电|来电|回电|回访|回拨|加我(?:的)?微信)"
    r"|(?:联系我|给我回电|给我打电话|加我微信)吧?(?:[,。;!]|$)"
)
_UNCERTAIN_REQUEST = re.compile(
    r"[?“”「」\"']|请问|能否|可否|是否|能不能|可不可以|吗|如果|假设|假如|例子|示范|样例|测试|"
    r"不想|不要|不用|不必|不需要|无需|拒绝|不愿|不同意|没同意|别|勿|禁止|取消|撤销|删除|"
    r"不是我|不是本人|朋友|同事|同学|家人|父母|爸|妈|孩子|同伴|对方|他的|她的|转述"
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


def form_phone(value: str) -> str:
    """表单复用聊天手机号格式，但必须整项匹配，不能从混合文本里选取号码。"""
    match = _PHONE.fullmatch(value)
    if match is None:
        raise ValueError("请填写有效的手机号码")
    phone = re.sub(r"\D", "", match[1])
    if phone == CONTACT_EXAMPLE_PHONE:
        raise ValueError("请填写本人的手机号码")
    return phone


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
    wechat = next(iter(wechats), None)
    return Contact(
        name=salutation[1] if salutation else None,
        phone=next(iter(phones), None),
        wechat=wechat,
        remark=_contact_remark(text, wechat),
    )


def redact_remark(text: str, wechat: str | None = None) -> str:
    """兼顾备注中重复出现的裸微信号、邮箱和其他长号码。"""
    text = redact_contacts(text)
    if wechat:
        text = re.sub(re.escape(wechat), "[已隐藏]", text, flags=re.I)
    text = re.sub(r"[\w.+-]+@[\w.-]+\.\w+|\d{7,}", "[已隐藏]", text, flags=re.ASCII)
    return text.replace(",", "，")


def _contact_remark(text: str, wechat: str | None) -> str | None:
    """只摘录显式备注和联系偏好，避免把整段咨询或联系方式抄入备注。"""
    text = redact_remark(text, wechat)
    parts = []
    for clause in re.split(r"[，。;!?\n]+", text):
        label = _REMARK_LABEL.search(clause)
        if label:
            clause = clause[label.end() :]
        elif not _CALLBACK.search(clause):
            continue
        clause = clause.strip()
        if clause and clause not in parts:
            parts.append(clause)
    return "，".join(parts) or None


def explicit_registration(value: str) -> bool:
    """模型不可用时，仅明确要求登记或回电的本人联系方式可独立提交。"""
    text = clean_text(value)
    return (
        not _UNCERTAIN_REQUEST.search(text)
        and bool(_EXPLICIT_REQUEST.search(text))
        and registration_contact(text) is not None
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


def clean_saved_answer(text: str) -> str:
    """旧版回执可能在 FAQ 或登记确认后追加了已停用的号码。"""
    cleaned, removed = _LEGACY_ADVISOR_LINE.subn("", text)
    if not removed:
        return text
    return cleaned.strip() or "暂时无法提供顾问电话，您可以继续在这里咨询。"


def confirms_registration(value: str) -> bool:
    return any(
        _REGISTRATION_CONFIRMATION.search(clause.strip())
        and not _REGISTRATION_CONDITION.match(clause.strip())
        for clause in re.split(r"[，,。！!？?；;\n]", clean_text(value))
    )
