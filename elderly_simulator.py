from __future__ import annotations

import json
import urllib.request
from typing import Callable, Dict, List, Optional

from azure_chat_client import AzureChatCompletionsClient
from prompts import ELDERLY_SIMULATOR_SYSTEM_PROMPT


PERSONA_NOTES = {
    "loneliness": "老人主要感到独居后的冷清，常从吃饭、晚上、屋里安静说起。",
    "lonely_daily": "老人是一般日常聊天场景，孤独但不强烈执念化。",
    "children_relationship": "老人反复在意女儿半年很少来看，容易觉得自己不被需要。",
    "health_anxiety": "老人偶尔头痛，会担心身体是不是出了大问题。",
}


class ElderlySimulatorAgent:
    """LLM elderly user simulator for experiment turns."""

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

    def next_utterance(
        self,
        *,
        persona: str,
        dialogue_history: List[Dict[str, str]],
        last_agent_reply: str = "",
        mode: str = "daily_chat",
    ) -> str:
        user_prompt = {
            "mode": mode,
            "persona": persona,
            "persona_note": PERSONA_NOTES.get(persona, "按给定 persona 生成老人下一句话。"),
            "last_agent_reply": last_agent_reply,
            "dialogue_history": dialogue_history[-12:],
            "instruction": "请生成老人下一句话。每次只说 1-2 句，符合老人语言习惯。",
        }
        return self.client.complete(
            [
                {"role": "system", "content": ELDERLY_SIMULATOR_SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(user_prompt, ensure_ascii=False)},
            ],
            temperature=0.9,
            max_completion_tokens=300,
        )
