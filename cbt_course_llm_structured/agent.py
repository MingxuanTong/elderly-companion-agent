from __future__ import annotations

import json
import os
from typing import Any

from cbt_course_llm_structured.azure_chat_client import AzureChatCompletionsClient
from cbt_course_llm_structured.lesson_1 import STAGES
from cbt_course_llm_structured.prompt import STRUCTURED_SYSTEM_PROMPT, build_turn_prompt
from cbt_course_llm_structured.schemas import AgentResult, StructuredDecision


class StructuredModelResponseError(RuntimeError):
    pass


class StructuredCourseAgent:
    def __init__(self, *, client: Any | None = None):
        self.client = client or self._client_from_env()

    @staticmethod
    def _client_from_env() -> AzureChatCompletionsClient:
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        api_key = os.getenv("AZURE_OPENAI_API_KEY")
        deployment = os.getenv("AZURE_OPENAI_COURSE_DEPLOYMENT") or os.getenv("AZURE_OPENAI_DEPLOYMENT")
        if not endpoint or not api_key or not deployment:
            raise RuntimeError("Azure OpenAI 课程配置不完整。")
        return AzureChatCompletionsClient(
            endpoint=endpoint,
            api_key=api_key,
            deployment=deployment,
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
        )

    def decide(
        self,
        *,
        stage: str,
        allowed_next_stages: list[str],
        allowed_attachment_keys: list[str],
        content: str,
        relevant_state: dict[str, Any],
    ) -> AgentResult:
        attachment_schema: dict[str, Any]
        if allowed_attachment_keys:
            attachment_schema = {
                "anyOf": [
                    {"type": "string", "enum": sorted(allowed_attachment_keys)},
                    {"type": "null"},
                ]
            }
        else:
            attachment_schema = {"type": "null"}
        schema = {
            "type": "object",
            "properties": {
                "reply": {"type": "string"},
                "answer_status": {"type": "string", "enum": ["accepted", "retry"]},
                "next_stage": {"type": "string", "enum": STAGES},
                "extracted_text": {"type": "string"},
                "quiz_correct": {"anyOf": [{"type": "boolean"}, {"type": "null"}]},
                "goals": {"type": "array", "items": {"type": "string"}, "maxItems": 5},
                "attachment_key": attachment_schema,
                "course_completed": {"type": "boolean"},
            },
            "required": [
                "reply",
                "answer_status",
                "next_stage",
                "extracted_text",
                "quiz_correct",
                "goals",
                "attachment_key",
                "course_completed",
            ],
            "additionalProperties": False,
        }
        completion = self.client.complete_with_metadata(
            [
                {"role": "system", "content": STRUCTURED_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": build_turn_prompt(
                        stage=stage,
                        allowed_next_stages=allowed_next_stages,
                        allowed_attachment_keys=allowed_attachment_keys,
                        content=content,
                        relevant_state=relevant_state,
                    ),
                },
            ],
            max_completion_tokens=900,
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "structured_course_turn", "strict": True, "schema": schema},
            },
        )
        try:
            decision = StructuredDecision.model_validate(json.loads(completion.text))
        except (json.JSONDecodeError, ValueError) as exc:
            raise StructuredModelResponseError("结构化课程模型返回无法验证的结果。") from exc
        return AgentResult(decision=decision, completion=completion)
