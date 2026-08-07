from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from cbt_course_llm_structured.azure_chat_client import ChatCompletionResult


class CourseMessageCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=2000)
    idempotency_key: str = Field(min_length=8, max_length=80)


class StructuredDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str = Field(min_length=1, max_length=3000)
    answer_status: Literal["accepted", "retry"]
    next_stage: str = Field(min_length=1, max_length=40)
    extracted_text: str = Field(default="", max_length=2000)
    quiz_correct: bool | None = None
    goals: list[str] = Field(default_factory=list, max_length=5)
    attachment_key: str | None = Field(default=None, max_length=40)
    course_completed: bool = False


@dataclass(frozen=True)
class AgentResult:
    decision: StructuredDecision
    completion: ChatCompletionResult


@dataclass(frozen=True)
class TurnResult:
    reply: str
    state: dict[str, Any]
    trace: dict[str, Any]
    attachment: dict[str, Any] = field(default_factory=dict)
    completion: ChatCompletionResult | None = None
