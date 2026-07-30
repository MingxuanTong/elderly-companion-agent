from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class InviteLogin(BaseModel):
    code: str = Field(min_length=3, max_length=200)


class ConsentInput(BaseModel):
    agreed: bool


class ConversationCreate(BaseModel):
    mode: Literal["daily_chat", "cbt"]
    lesson_id: str | None = Field(default=None, pattern=r"^lesson-[1-8]$")


class MessageCreate(BaseModel):
    content: str = Field(min_length=1)
    idempotency_key: str = Field(min_length=8, max_length=80)


class AdminLogin(BaseModel):
    password: str = Field(min_length=1, max_length=300)
