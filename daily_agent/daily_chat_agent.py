from __future__ import annotations

import urllib.request
from typing import Callable, Dict, List, Optional

from daily_agent.agent_runtime import AgentTurnResult, complete_with_metadata_compat
from daily_agent.azure_chat_client import AzureChatCompletionsClient
from daily_agent.prompt import DAILY_CHAT_SYSTEM_PROMPT


class DailyChatAgent:
    """LLM-only daily companionship agent."""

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
        messages = [{"role": "system", "content": DAILY_CHAT_SYSTEM_PROMPT}]
        messages.extend(self._to_chat_messages(dialogue_history))
        completion = complete_with_metadata_compat(
            self.client,
            messages,
            temperature=0.8,
            max_completion_tokens=500,
        )
        return AgentTurnResult(reply=completion.text, mode="daily_chat", completion=completion)

    def _to_chat_messages(self, dialogue_history: List[Dict[str, str]]) -> List[Dict[str, str]]:
        messages = []
        for item in dialogue_history[-12:]:
            role = item.get("role")
            content = item.get("content", "")
            if not content:
                continue
            if role == "elderly":
                messages.append({"role": "user", "content": content})
            elif role == "agent":
                messages.append({"role": "assistant", "content": content})
        return messages
