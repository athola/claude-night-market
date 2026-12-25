"""Model providers for the phantom agent loop.

The loop speaks one message format internally: content blocks of
``text``, ``tool_use`` and ``tool_result``, as the Anthropic Messages API
defines them. A provider is a client whose ``beta.messages.create``
accepts that format and answers in it, so the loop, the safety gates and
the display toolkit do not change with the model behind them.

- ``anthropic``: the Anthropic SDK client, using its computer-use tools.
- ``openai-compatible``: any Chat Completions endpoint that accepts
  function calls and images (OpenAI, an OpenRouter or vLLM server, a
  local Ollama). The computer, shell and editor tools are sent as plain
  functions, and screenshots go back as images in a user message.
"""

from __future__ import annotations

from typing import Any

import anthropic

from phantom.providers.openai_compat import (
    DEFAULT_BASE_URL,
    InvalidToolUse,
    OpenAICompatClient,
    ProviderError,
    is_openai_url,
)

__all__ = [
    "DEFAULT_BASE_URL",
    "PROVIDERS",
    "InvalidToolUse",
    "OpenAICompatClient",
    "ProviderError",
    "is_openai_url",
    "make_client",
]

#: Provider names accepted by ``LoopConfig.provider`` and ``--provider``.
PROVIDERS = ("anthropic", "openai-compatible")


def make_client(provider: str, api_key: str, base_url: str | None = None) -> Any:
    """Build the client for ``provider``."""
    if provider == "anthropic":
        if base_url:
            return anthropic.Anthropic(api_key=api_key, base_url=base_url)
        return anthropic.Anthropic(api_key=api_key)
    if provider == "openai-compatible":
        return OpenAICompatClient(api_key=api_key, base_url=base_url)
    raise ValueError(
        f"Unknown provider {provider!r}; expected one of {', '.join(PROVIDERS)}"
    )
