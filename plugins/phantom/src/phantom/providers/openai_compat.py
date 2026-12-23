"""Run the phantom loop against any OpenAI-compatible Chat Completions API.

``OpenAICompatClient.beta.messages.create`` takes the same arguments the
loop passes to the Anthropic SDK and returns an object of the same shape:
``content`` blocks, ``usage`` and ``stop_reason``. Inside, it translates
the request to a Chat Completions call and the reply back.

What changes on the way:

- The computer, shell and editor tools become plain JSON-schema
  functions with the same names and argument keys, so the display
  toolkit runs the actions unchanged.
- A ``tool_result`` becomes a ``tool`` message with its text. Chat
  Completions does not take images in a ``tool`` message, so each
  screenshot follows in one ``user`` message as an image.
- ``betas`` and ``thinking`` have no equivalent and are dropped.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any

__all__ = [
    "DEFAULT_BASE_URL",
    "OpenAICompatClient",
    "ProviderError",
    "to_chat_messages",
    "to_chat_tools",
]

DEFAULT_BASE_URL = "https://api.openai.com/v1"

#: Actions the display toolkit implements, offered to the model by name.
COMPUTER_ACTIONS = [
    "screenshot",
    "left_click",
    "right_click",
    "middle_click",
    "double_click",
    "triple_click",
    "mouse_move",
    "cursor_position",
    "left_click_drag",
    "left_mouse_down",
    "left_mouse_up",
    "type",
    "key",
    "hold_key",
    "scroll",
    "wait",
]

_COORD = {
    "type": "array",
    "items": {"type": "integer"},
    "minItems": 2,
    "maxItems": 2,
}

#: Chat Completions finish reasons mapped to the loop's stop reasons.
_STOP_REASONS = {
    "stop": "end_turn",
    "tool_calls": "tool_use",
    "function_call": "tool_use",
    "length": "max_tokens",
    "content_filter": "refusal",
}

Transport = Callable[[str, dict[str, str], bytes, float], dict[str, Any]]


class ProviderError(Exception):
    """A request to the provider failed: network, HTTP status or bad reply."""


@dataclass
class _Block:
    """One content block, shaped like an Anthropic SDK block."""

    type: str
    text: str = ""
    id: str = ""
    name: str = ""
    input: dict[str, Any] = field(default_factory=dict)

    def model_dump(self) -> dict[str, Any]:
        data = asdict(self)
        if self.type == "text":
            return {"type": "text", "text": self.text}
        return {k: data[k] for k in ("type", "id", "name", "input")}


@dataclass
class _Usage:
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class _Response:
    content: list[_Block]
    usage: _Usage
    stop_reason: str


def _computer_function(tool: dict[str, Any]) -> dict[str, Any]:
    width = tool.get("display_width_px", 0)
    height = tool.get("display_height_px", 0)
    actions = list(COMPUTER_ACTIONS)
    properties: dict[str, Any] = {
        "action": {"type": "string", "enum": actions},
        "coordinate": _COORD,
        "start_coordinate": _COORD,
        "text": {
            "type": "string",
            "description": "Text to type, a key such as ctrl+s, or a "
            "modifier to hold during a click.",
        },
        "scroll_direction": {
            "type": "string",
            "enum": ["up", "down", "left", "right"],
        },
        "scroll_amount": {"type": "integer"},
        "duration": {"type": "number", "description": "Seconds."},
    }
    if tool.get("enable_zoom"):
        actions.append("zoom")
        properties["region"] = {
            "type": "array",
            "items": {"type": "integer"},
            "minItems": 4,
            "maxItems": 4,
            "description": "x1, y1, x2, y2 of the area to view.",
        }
    return {
        "type": "function",
        "function": {
            "name": "computer",
            "description": (
                f"Control a {width}x{height} pixel screen. Coordinates are "
                "[x, y] in pixels from the top-left corner. Each action "
                "returns a screenshot of the result."
            ),
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": ["action"],
            },
        },
    }


_BASH_FUNCTION = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a shell command and return its output.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
}

_EDITOR_FUNCTION = {
    "type": "function",
    "function": {
        "name": "str_replace_based_edit_tool",
        "description": "View, create, or edit a text file.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "enum": ["view", "create", "str_replace"],
                },
                "path": {"type": "string"},
                "file_text": {"type": "string"},
                "old_str": {"type": "string"},
                "new_str": {"type": "string"},
            },
            "required": ["command", "path"],
        },
    },
}


def to_chat_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Translate the loop's tool list into Chat Completions functions."""
    functions: list[dict[str, Any]] = []
    for tool in tools:
        name = tool.get("name")
        if name == "computer":
            functions.append(_computer_function(tool))
        elif name == "bash":
            functions.append(_BASH_FUNCTION)
        elif name == "str_replace_based_edit_tool":
            functions.append(_EDITOR_FUNCTION)
        else:
            raise ProviderError(f"No function translation for tool {name!r}")
    return functions


def _tool_result_parts(block: dict[str, Any]) -> tuple[str, list[str]]:
    """Split a tool_result into its text and its base64 PNG images."""
    content = block.get("content", "")
    texts: list[str] = []
    images: list[str] = []
    if isinstance(content, str):
        texts.append(content)
    else:
        for item in content:
            if item.get("type") == "text":
                texts.append(str(item.get("text", "")))
            elif item.get("type") == "image":
                data = item.get("source", {}).get("data")
                if data:
                    images.append(data)
    text = "\n".join(t for t in texts if t)
    if images:
        text = (text + "\n" if text else "") + "Screenshot attached below."
    if block.get("is_error"):
        text = f"Error: {text}" if text else "Error"
    return text or "(no output)", images


def _assistant_message(content: list[dict[str, Any]]) -> dict[str, Any]:
    texts = [b.get("text", "") for b in content if b.get("type") == "text"]
    calls = [
        {
            "id": b["id"],
            "type": "function",
            "function": {"name": b["name"], "arguments": json.dumps(b["input"])},
        }
        for b in content
        if b.get("type") == "tool_use"
    ]
    message: dict[str, Any] = {
        "role": "assistant",
        "content": "\n".join(t for t in texts if t) or None,
    }
    if calls:
        message["tool_calls"] = calls
    return message


def _user_messages(content: Any) -> list[dict[str, Any]]:
    if isinstance(content, str):
        return [{"role": "user", "content": content}]
    out: list[dict[str, Any]] = []
    images: list[str] = []
    for block in content:
        if block.get("type") == "tool_result":
            text, block_images = _tool_result_parts(block)
            out.append(
                {
                    "role": "tool",
                    "tool_call_id": block["tool_use_id"],
                    "content": text,
                }
            )
            images.extend(block_images)
        elif block.get("type") == "text":
            out.append({"role": "user", "content": block.get("text", "")})
    if images:
        parts: list[dict[str, Any]] = [
            {"type": "text", "text": "Screen after the last actions:"}
        ]
        parts.extend(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{data}"},
            }
            for data in images
        )
        out.append({"role": "user", "content": parts})
    return out


def to_chat_messages(
    messages: list[dict[str, Any]],
    system: str | None = None,
) -> list[dict[str, Any]]:
    """Translate the loop's message history into Chat Completions messages."""
    chat: list[dict[str, Any]] = []
    if system:
        chat.append({"role": "system", "content": system})
    for message in messages:
        if message["role"] == "assistant":
            chat.append(_assistant_message(message["content"]))
        else:
            chat.extend(_user_messages(message["content"]))
    return chat


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def from_chat_response(payload: dict[str, Any]) -> _Response:
    """Translate a Chat Completions reply into the loop's response shape."""
    try:
        choice = payload["choices"][0]
        message = choice["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise ProviderError(f"Reply has no choices: {payload!r:.200}") from e

    blocks: list[_Block] = []
    if message.get("content"):
        blocks.append(_Block(type="text", text=str(message["content"])))
    for call in message.get("tool_calls") or []:
        function = call.get("function", {})
        blocks.append(
            _Block(
                type="tool_use",
                id=str(call.get("id", "")),
                name=str(function.get("name", "")),
                input=_parse_arguments(function.get("arguments")),
            )
        )

    usage = payload.get("usage") or {}
    finish = choice.get("finish_reason") or "stop"
    return _Response(
        content=blocks,
        usage=_Usage(
            input_tokens=int(usage.get("prompt_tokens", 0) or 0),
            output_tokens=int(usage.get("completion_tokens", 0) or 0),
        ),
        stop_reason=_STOP_REASONS.get(finish, finish),
    )


def _opener() -> urllib.request.OpenerDirector:
    """Return an opener for http and https alone.

    The URL comes from ``--base-url``. ``urlopen`` would also read a
    ``file:`` one, and would follow a redirect with the API key attached.
    Plain http stays, because local model servers use it.
    """
    opener = urllib.request.OpenerDirector()
    for handler in (
        urllib.request.ProxyHandler(),
        urllib.request.HTTPHandler(),
        urllib.request.HTTPSHandler(),
        urllib.request.HTTPErrorProcessor(),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.UnknownHandler(),
    ):
        opener.add_handler(handler)
    return opener


def _urllib_transport(
    url: str, headers: dict[str, str], body: bytes, timeout: float
) -> dict[str, Any]:
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with _opener().open(request, timeout=timeout) as response:
            data: dict[str, Any] = json.loads(response.read().decode("utf-8"))
            return data
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")[:500]
        raise ProviderError(f"HTTP {e.code} from {url}: {detail}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise ProviderError(f"Could not reach {url}: {e}") from e
    except ValueError as e:
        raise ProviderError(f"Reply from {url} is not JSON: {e}") from e


class _Messages:
    def __init__(self, client: OpenAICompatClient) -> None:
        self._client = client

    def create(self, **kwargs: Any) -> _Response:
        return self._client.create(**kwargs)


class _Beta:
    def __init__(self, client: OpenAICompatClient) -> None:
        self.messages = _Messages(client)


class OpenAICompatClient:
    """A client with the Anthropic SDK's ``beta.messages.create`` surface."""

    def __init__(
        self,
        api_key: str = "",
        base_url: str | None = None,
        timeout: float = 120.0,
        transport: Transport | None = None,
    ) -> None:
        self.api_key = api_key
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self._transport = transport or _urllib_transport
        self.beta = _Beta(self)

    def create(self, **kwargs: Any) -> _Response:
        body: dict[str, Any] = {
            "model": kwargs["model"],
            "max_tokens": kwargs.get("max_tokens", 4096),
            "messages": to_chat_messages(kwargs["messages"], kwargs.get("system")),
        }
        tools = kwargs.get("tools")
        if tools:
            body["tools"] = to_chat_tools(tools)
        headers = {"Content-Type": "application/json"}
        # A local server such as Ollama takes no key, so none is sent.
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = self._transport(
            f"{self.base_url}/chat/completions",
            headers,
            json.dumps(body).encode("utf-8"),
            self.timeout,
        )
        return from_chat_response(payload)
