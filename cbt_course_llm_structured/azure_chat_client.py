"""Azure client boundary for the structured experiment.

The transport is shared with the existing course so credentials, request metadata,
and Azure error handling remain identical while the experiment owns its prompts
and orchestration.
"""

from cbt_course.azure_chat_client import AzureChatCompletionsClient, ChatCompletionResult

__all__ = ["AzureChatCompletionsClient", "ChatCompletionResult"]
