"""LLM 结构化输出 schema（仅生产者内部使用）。

字段保持宽松：模型偶尔会少给字段或把要点写成字符串，适配器会做二次清洗，
避免单题格式波动导致整批出题失败。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LLMOption(BaseModel):
    label: str = ""
    text: str = ""


class LLMIndefiniteQuestion(BaseModel):
    stem: str = ""
    options: list[LLMOption] = Field(default_factory=list)
    correctLabels: list[str] = Field(default_factory=list)
    explanation: str = ""


class LLMIndefiniteResponse(BaseModel):
    questions: list[LLMIndefiniteQuestion] = Field(default_factory=list)


class LLMTextQuestion(BaseModel):
    stem: str = ""
    referenceAnswer: Any = None
    explanation: str = ""


class LLMTextResponse(BaseModel):
    questions: list[LLMTextQuestion] = Field(default_factory=list)


class LLMScenarioQuestion(LLMTextQuestion):
    scenario: str = ""


class LLMScenarioResponse(BaseModel):
    questions: list[LLMScenarioQuestion] = Field(default_factory=list)
