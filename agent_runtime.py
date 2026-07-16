from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Generator, Optional

from azure_chat_client import ChatCompletionResult


@dataclass
class AgentTurnResult:
    """Serializable result for one application-facing agent turn."""

    reply: str
    mode: str
    trace: Dict[str, Any] = field(default_factory=dict)
    runtime_state: Dict[str, Any] = field(default_factory=dict)
    safety_event: Optional[str] = None
    completion: Optional[ChatCompletionResult] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        return data


def complete_with_metadata_compat(client: Any, messages, **kwargs) -> ChatCompletionResult:
    """Use rich completion metadata when supported without breaking test clients."""

    if hasattr(client, "complete_with_metadata"):
        return client.complete_with_metadata(messages, **kwargs)
    return ChatCompletionResult(text=client.complete(messages, **kwargs))


def stream_with_metadata_compat(
    client: Any,
    messages,
    **kwargs,
) -> Generator[str, None, ChatCompletionResult]:
    """Stream when supported, otherwise preserve compatibility with simple clients."""

    if hasattr(client, "stream_with_metadata"):
        return (yield from client.stream_with_metadata(messages, **kwargs))
    completion = complete_with_metadata_compat(client, messages, **kwargs)
    yield completion.text
    return completion
