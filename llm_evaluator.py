from __future__ import annotations

import json
import urllib.request
from typing import Callable, Dict, List, Optional

from azure_chat_client import AzureChatCompletionsClient
from prompts import CBT_SUPPORT_EVALUATOR_PROMPT, DAILY_CHAT_EVALUATOR_PROMPT


class LLMEvaluator:
    """LLM judge for experiment dialogue history."""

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

    def evaluate(
        self,
        *,
        persona: str,
        dialogue_history: List[Dict[str, str]],
        mode: str = "daily_chat",
    ) -> Dict[str, object]:
        prompt = CBT_SUPPORT_EVALUATOR_PROMPT if mode == "cbt_support" else DAILY_CHAT_EVALUATOR_PROMPT
        payload = {
            "mode": mode,
            "persona": persona,
            "dialogue_history": dialogue_history,
        }
        text = self.client.complete(
            [
                {"role": "system", "content": prompt},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0.0,
            max_completion_tokens=1800,
            response_format={"type": "json_object"},
        )
        return self._parse_json_object(text)

    def _parse_json_object(self, text: str) -> Dict[str, object]:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            lines = cleaned.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].startswith("```"):
                lines = lines[:-1]
            cleaned = "\n".join(lines).strip()
        parsed = json.loads(cleaned)
        if not isinstance(parsed, dict):
            raise RuntimeError("Evaluator response was not a JSON object.")
        return parsed
