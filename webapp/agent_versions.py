from __future__ import annotations

import hashlib
from dataclasses import dataclass

from llm_cbt.prompt import LLM_CBT_SYSTEM_PROMPT
from prompts import DAILY_CHAT_SYSTEM_PROMPT
from webapp.config import settings
from webapp.courses import course_definition_sha256


@dataclass(frozen=True)
class AgentVersion:
    label: str
    prompt_sha256: str


def _prompt_sha256(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


def agent_version_for_mode(mode: str, lesson_id: str | None = None) -> AgentVersion:
    if mode == "cbt" and lesson_id:
        return AgentVersion(
            label=settings.cbt_course_version,
            prompt_sha256=course_definition_sha256(),
        )
    if mode == "cbt":
        return AgentVersion(
            label=settings.cbt_agent_version,
            prompt_sha256=_prompt_sha256(LLM_CBT_SYSTEM_PROMPT),
        )
    if mode == "daily_chat":
        return AgentVersion(
            label=settings.daily_chat_agent_version,
            prompt_sha256=_prompt_sha256(DAILY_CHAT_SYSTEM_PROMPT),
        )
    raise ValueError(f"Unsupported conversation mode: {mode}")
