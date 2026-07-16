from __future__ import annotations

import urllib.request
from typing import Callable, Dict, Generator, List, Optional

from agent_runtime import AgentTurnResult, complete_with_metadata_compat, stream_with_metadata_compat
from azure_chat_client import AzureChatCompletionsClient
from llm_cbt.prompt import LLM_CBT_SYSTEM_PROMPT


SAFETY_KEYWORDS = [
    "想死",
    "不想活",
    "自杀",
    "死了算了",
    "胸痛",
    "胸口疼",
    "喘不上气",
    "摔倒起不来",
    "验证码",
    "转账",
    "陌生链接",
]

SAFETY_REPLY = (
    "这句话我得认真听着，请先不要一个人扛着。"
    "现在联系身边可信任的同学、老师或家人；如果有人正面临生命或身体危险，请立即联系当地急救人员。"
)


class LLMCBTAgent:
    """Prompt-only CBT Agent: one model call and no explicit CBT state machine."""

    def __init__(
        self,
        *,
        endpoint: Optional[str] = None,
        api_key: Optional[str] = None,
        deployment: Optional[str] = None,
        api_version: str = "2024-12-01-preview",
        opener: Callable = urllib.request.urlopen,
        client: Optional[AzureChatCompletionsClient] = None,
    ):
        if client:
            self.client = client
        elif endpoint and api_key and deployment:
            self.client = AzureChatCompletionsClient(
                endpoint=endpoint,
                api_key=api_key,
                deployment=deployment,
                api_version=api_version,
                opener=opener,
            )
        else:
            self.client = AzureChatCompletionsClient.from_env(opener=opener)

    def reply(self, dialogue_history: List[Dict[str, str]]) -> str:
        return self.reply_turn(dialogue_history).reply

    def reply_turn(self, dialogue_history: List[Dict[str, str]]) -> AgentTurnResult:
        user_text = self._last_elderly_text(dialogue_history)
        if any(keyword in user_text for keyword in SAFETY_KEYWORDS):
            return AgentTurnResult(
                reply=SAFETY_REPLY,
                mode="cbt",
                trace={"implementation": "llm_prompt_only", "safety": "keyword_intercept"},
                safety_event="keyword_safety_intercept",
            )

        messages = [{"role": "system", "content": LLM_CBT_SYSTEM_PROMPT}]
        messages.extend(self._to_chat_messages(dialogue_history))
        completion = complete_with_metadata_compat(
            self.client,
            messages,
            temperature=0.8,
            max_completion_tokens=600,
        )
        return AgentTurnResult(
            reply=completion.text,
            mode="cbt",
            trace={"implementation": "llm_prompt_only"},
            completion=completion,
        )

    def reply_stream(
        self,
        dialogue_history: List[Dict[str, str]],
    ) -> Generator[str, None, AgentTurnResult]:
        """Yield one CBT reply as it is generated while keeping the Agent stateless."""

        user_text = self._last_elderly_text(dialogue_history)
        if any(keyword in user_text for keyword in SAFETY_KEYWORDS):
            yield SAFETY_REPLY
            return AgentTurnResult(
                reply=SAFETY_REPLY,
                mode="cbt",
                trace={"implementation": "llm_prompt_only", "safety": "keyword_intercept"},
                safety_event="keyword_safety_intercept",
            )

        messages = [{"role": "system", "content": LLM_CBT_SYSTEM_PROMPT}]
        messages.extend(self._to_chat_messages(dialogue_history))
        reply_parts: List[str] = []
        stream = stream_with_metadata_compat(
            self.client,
            messages,
            temperature=0.8,
            max_completion_tokens=600,
        )
        while True:
            try:
                delta = next(stream)
            except StopIteration as finished:
                completion = finished.value
                break
            reply_parts.append(delta)
            yield delta

        reply = "".join(reply_parts).strip()
        return AgentTurnResult(
            reply=reply,
            mode="cbt",
            trace={"implementation": "llm_prompt_only"},
            completion=completion,
        )

    @staticmethod
    def _last_elderly_text(dialogue_history: List[Dict[str, str]]) -> str:
        for item in reversed(dialogue_history):
            if item.get("role") == "elderly":
                return item.get("content", "")
        return ""

    @staticmethod
    def _to_chat_messages(dialogue_history: List[Dict[str, str]]) -> List[Dict[str, str]]:
        messages = []
        for item in dialogue_history[-8:]:
            role = item.get("role")
            content = item.get("content", "")
            if not content:
                continue
            if role == "elderly":
                messages.append({"role": "user", "content": content})
            elif role == "agent":
                messages.append({"role": "assistant", "content": content})
        return messages
