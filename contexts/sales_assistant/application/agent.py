"""用项目共享的文本 JSON 模型接口运行受限的咨询工具决策。"""

import json
import os
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, model_validator

from contexts.sales_assistant.domain.models import Conversation, Intent
from contexts.sales_assistant.domain.rules import redact_contacts
from contexts.sales_assistant.telemetry import outcomes
from shared.common.exception import LLMUnavailableError
from shared.infrastructure.llm.json_chat import chat_json
from shared.infrastructure.llm.port import LLMPort
from shared.infrastructure.observability.logging import get_logger

logger = get_logger(__name__)
Action = Literal[
    "catalog",
    "choose",
    "course_detail",
    "list_courses",
    "duration",
    "faq",
    "capture_lead",
    "human",
    "employment",
    "clarify",
    "out_of_scope",
    "respond",
]
ResponseModel = TypeVar("ResponseModel", bound=BaseModel)
ModelSource = LLMPort | Callable[[], LLMPort]
FINAL_ACTIONS = {"clarify", "out_of_scope", "respond"}


class ModelCallFailed(LLMUnavailableError):
    """模型调用中断，可用已经过校验的工具结果继续。"""


class AgentPolicy(BaseModel):
    support_phone: str = Field(min_length=1, max_length=32, pattern=r"^\+?[\d() -]*\d[\d() -]*$")
    employment_guaranteed: bool
    platform_role: str
    max_tool_steps: int = Field(gt=0, le=12)
    history_message_chars: int = Field(gt=0, le=2000)
    planner: list[str]
    responder: list[str]


@lru_cache(maxsize=1)
def agent_policy() -> AgentPolicy:
    file = Path(__file__).resolve().parents[1] / "assistant-policy.json"
    values = json.loads(file.read_text(encoding="utf-8"))
    override = os.getenv("SALES_SUPPORT_PHONE")
    if override is not None:
        values["support_phone"] = override.strip()
    return AgentPolicy.model_validate(values)


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: Action
    query: str | None = Field(default=None, max_length=200)
    direction: str | None = Field(default=None, max_length=96)
    job: str | None = Field(default=None, max_length=96)
    course: str | None = Field(default=None, max_length=128)
    item_id: str | None = Field(default=None, max_length=64)
    number: int | None = Field(default=None, ge=0, le=9999, strict=True)
    duration_mode: Literal["course_time", "study_days"] | None = None
    daily_minutes: int | None = Field(default=None, gt=0, le=1440, strict=True)
    intent: Intent | None = None
    declined_contact: bool = False
    note: str | None = Field(default=None, max_length=240)

    @model_validator(mode="after")
    def require_duration_mode(self):
        if self.action == "duration" and self.duration_mode is None:
            raise ValueError("duration_mode is required for duration")
        return self


_PLAN_SCHEMA = json.dumps(Plan.model_json_schema(), ensure_ascii=False)


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    answer: Literal[""] | Annotated[str, Field(min_length=2, max_length=600)]
    invited_contact: bool = False


class ConsultingAgent:
    def __init__(self, llm: ModelSource, policy: AgentPolicy):
        self.llm = llm
        self.policy = policy

    def history(self, before: Conversation) -> list[dict[str, str]]:
        return [
            {
                "role": item.role,
                "text": redact_contacts(item.text)[: self.policy.history_message_chars],
            }
            for item in before.history[-2:]
        ]

    def decide(self, payload: dict) -> Plan:
        return self._call("decision", payload, Plan, [*self.policy.planner, _PLAN_SCHEMA])

    def respond(self, payload: dict) -> Answer:
        return self._call("answer", payload, Answer, self.policy.responder)

    def _call(
        self, phase: str, payload: dict, schema: type[ResponseModel], instructions: list[str]
    ) -> ResponseModel:
        prompt = json.dumps({"phase": phase, **payload}, ensure_ascii=False)
        try:
            llm = self.llm() if callable(self.llm) else self.llm
            result = chat_json(llm, prompt, schema=schema, system="\n".join(instructions))
        except Exception as exc:
            outcomes.record("deepseek", False)
            logger.warning(
                "sales agent model unavailable", phase=phase, error_type=type(exc).__name__
            )
            raise ModelCallFailed() from None
        outcomes.record("deepseek", result is not None)
        if result is None:
            raise LLMUnavailableError()
        return result
