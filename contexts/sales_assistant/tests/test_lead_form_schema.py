"""营销留资表单的参数校验、脱敏与旧聊天契约兼容性。"""

import pytest
from pydantic import ValidationError

from contexts.sales_assistant.domain.models import LeadForm
from contexts.sales_assistant.interface.schemas import ChatRequest

_WINDOW = {"conversationId": "form-window", "userId": "visitor-1"}
_SUBMIT = {**_WINDOW, "message": "提交联系方式"}
_OPTION = {"tableId": "table-1", "itemId": "job-1"}


@pytest.mark.parametrize(
    ("fields", "expected_phone", "expected_wechat"),
    [
        ({"phone": "13800008123"}, "13800008123", None),
        ({"phone": "86-138-0000-8123", "wechat": "  "}, "13800008123", None),
        ({"phone": None, "wechat": "Abcd_2"}, None, "abcd_2"),
        ({"wechat": "X" * 20}, None, "x" * 20),
        (
            {"phone": " ＋８６ １３８ ００００ ８１２３ ", "wechat": " WX-Name "},
            "13800008123",
            "wx-name",
        ),
    ],
)
def test_form_contact_normalization(fields, expected_phone, expected_wechat):
    turn = ChatRequest.model_validate({**_SUBMIT, "leadForm": {"name": "小李", **fields}}).to_turn()
    assert turn.message == "提交联系方式" and turn.selection is None
    contact = turn.leadForm.to_contact()
    assert contact.name == "小李" and contact.remark is None
    assert (contact.phone, contact.wechat) == (expected_phone, expected_wechat)


@pytest.mark.parametrize("name", ["李 明", "欧阳女士", "阿布·巴", "Anne-Marie O’Neil", "王" * 64])
def test_form_name_and_remark_keep_only_redacted_callback_details(name):
    fields = {
        "name": f"  {name}  ",
        "phone": "13800008123",
        "wechat": "Demo_113",
        "remark": f"{name}，请周六下午回拨 138-0000-8123，备用微信 DEMO_113 或 demo@example.com",
    }
    request = ChatRequest.model_validate({**_SUBMIT, "leadForm": fields})
    turn = request.to_turn()
    contact = turn.leadForm.to_contact()
    assert contact.name == name
    assert "请周六下午回拨" in contact.remark
    for value in (name, "13800008123", "138-0000-8123", "Demo_113", "DEMO_113", "demo@example.com"):
        assert value not in contact.remark
        assert value not in repr((request, turn, turn.leadForm, contact))


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"name": "小李", "remark": "想咨询"},
        {"phone": "  ", "wechat": None},
        {"phone": "13800008123", "name": "张" * 65},
        {"phone": "13800008123", "name": "张1"},
        {"phone": "13800008123", "remark": "一" * 2001},
        {"phone": "13800008123", "wechat": "1wechat"},
        {"phone": "13800008123", "wechat": "a" * 21},
        {"phone": "13800008123", "wechat": "a bcd1"},
        {"phone": "13800008123", "wechat": "abc12"},
        {"phone": "12800008123", "wechat": "abc123"},
        {"phone": "13800008123 或 13800008124"},
        {"phone": "13800008123x"},
        {"phone": "+86 177 0000 0000"},
        {"phone": 13800008123},
        {"phone": "13800008123", "extra": "不支持的字段"},
    ],
)
def test_invalid_form_rejects_all_fields_even_when_one_contact_is_valid(fields):
    with pytest.raises(ValidationError) as error:
        LeadForm.model_validate({"name": "小李", **fields})
    assert "13800008123" not in str(error.value)


def test_legacy_chat_and_selection_still_convert_without_lead_form():
    request = ChatRequest.model_validate({**_WINDOW, "message": "你好"})
    assert request.to_turn().leadForm is None
    selection = ChatRequest.model_validate({**_WINDOW, "message": "第一项", "selection": _OPTION})
    assert selection.to_turn().selection.model_dump() == _OPTION


@pytest.mark.parametrize("accept", ["application/json", "text/event-stream"])
@pytest.mark.parametrize(
    "payload",
    [
        {**_SUBMIT, "leadForm": {"phone": "13800008123"}},
        {**_SUBMIT, "leadForm": {"name": None, "wechat": "Wechat_123"}},
        {**_SUBMIT, "leadForm": {"name": " 　", "phone": "13800008123"}},
        {**_WINDOW, "leadForm": {"name": "小王", "phone": "13800008123"}},
        {
            **_WINDOW,
            "message": "我的手机号是13800008123",
            "leadForm": {"name": "小王", "phone": "13800008123"},
        },
        {**_SUBMIT, "leadForm": {"name": "小王", "phone": "13800008123"}, "selection": _OPTION},
        {**_SUBMIT, "leadForm": {"name": "小王", "phone": "13800008123", "wechat": "错误微信号"}},
        {**_SUBMIT, "leadForm": {"name": "小王", "remark": "请下午联系"}},
    ],
)
def test_invalid_submission_uses_standard_error_before_streaming(client, fake_llm, accept, payload):
    response = client.post("/api/v1/sales/chat", headers={"Accept": accept}, json=payload)
    assert response.status_code == 400
    assert response.json()["code"] == 40000
    assert response.json()["traceId"] == response.headers["x-trace-id"]
    assert not any(
        secret in response.text
        for secret in ("13800008123", "Wechat_123", "错误微信号", "小王", "请下午联系")
    )
    assert not fake_llm.calls
