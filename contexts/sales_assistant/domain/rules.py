"""联系方式脱敏及已核实名称的规范化。"""

import re
import unicodedata

from contexts.sales_assistant.domain.models import Contact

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


def clean_text(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def name_key(value: str) -> str:
    return "".join(clean_text(value).casefold().split())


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


def redact_contacts(value: str) -> str:
    text = clean_text(value)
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
