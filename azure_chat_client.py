from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Dict, List, Optional


class AzureChatCompletionsClient:
    """Small stdlib Azure OpenAI Chat Completions client."""

    def __init__(
        self,
        *,
        endpoint: str,
        api_key: str,
        deployment: str,
        api_version: str = "2024-12-01-preview",
        timeout: int = 60,
        opener: Callable = urllib.request.urlopen,
    ):
        self.endpoint = endpoint.rstrip("/")
        self.api_key = api_key
        self.deployment = deployment
        self.api_version = api_version
        self.timeout = timeout
        self.opener = opener

    @classmethod
    def from_env(cls, *, opener: Callable = urllib.request.urlopen) -> "AzureChatCompletionsClient":
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        if not endpoint:
            raise RuntimeError("AZURE_OPENAI_ENDPOINT is not set.")

        api_key = os.getenv("AZURE_OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("AZURE_OPENAI_API_KEY is not set.")

        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT")
        if not deployment:
            raise RuntimeError("AZURE_OPENAI_DEPLOYMENT is not set.")

        return cls(
            endpoint=endpoint,
            api_key=api_key,
            deployment=deployment,
            api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"),
            opener=opener,
        )

    def complete(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: Optional[float] = None,
        max_completion_tokens: int = 1200,
        response_format: Optional[Dict[str, str]] = None,
    ) -> str:
        payload = {
            "messages": messages,
            "max_completion_tokens": max_completion_tokens,
        }
        if temperature == 1.0:
            payload["temperature"] = temperature
        if response_format:
            payload["response_format"] = response_format

        request = urllib.request.Request(
            self._chat_completions_url(),
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "api-key": self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with self.opener(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Azure OpenAI API request failed: {error.code} {detail}") from error
        except urllib.error.URLError as error:
            raise RuntimeError(f"Azure OpenAI API request failed: {error.reason}") from error

        return self._extract_text(body)

    def _chat_completions_url(self) -> str:
        deployment = urllib.parse.quote(self.deployment, safe="")
        query = urllib.parse.urlencode({"api-version": self.api_version})
        return f"{self.endpoint}/openai/deployments/{deployment}/chat/completions?{query}"

    def _extract_text(self, body: Dict[str, object]) -> str:
        choices = body.get("choices")
        if isinstance(choices, list) and choices:
            first_choice = choices[0]
            if isinstance(first_choice, dict):
                message = first_choice.get("message")
                if isinstance(message, dict):
                    content = message.get("content")
                    if isinstance(content, str) and content.strip():
                        return content.strip()
        raise RuntimeError("Azure OpenAI API response did not contain message content.")
