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
- A tool call whose arguments do not fit the function's schema becomes an
  ``InvalidToolUse`` block, which the loop answers without running it.
- ``betas`` and ``thinking`` have no equivalent and are dropped.
"""

from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

__all__ = [
    "DEFAULT_BASE_URL",
    "InvalidToolUse",
    "OpenAICompatClient",
    "ProviderError",
    "is_openai_url",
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

#: Chat Completions finish reasons mapped to the loop's stop reasons. Any
#: other reason is an error, so that a failed reply cannot pass as finished.
_STOP_REASONS = {
    "stop": "end_turn",
    "tool_calls": "tool_use",
    "length": "max_tokens",
    "content_filter": "refusal",
}

#: HTTP statuses worth another attempt, and the wait before each one.
_RETRY_STATUSES = (429, 500, 502, 503, 504)
_RETRY_DELAYS = (1, 4)
#: A server asking for a longer wait than this ends the run instead.
_MAX_RETRY_AFTER = 60

Transport = Callable[[str, dict[str, str], bytes, float], Any]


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
class InvalidToolUse(_Block):
    """A tool call that must not run; ``error`` tells the model why."""

    error: str = ""


@dataclass
class _Usage:
    input_tokens: int
    output_tokens: int


@dataclass
class _Response:
    content: list[_Block]
    #: None when the reply did not report its token counts.
    usage: _Usage | None
    stop_reason: str


def is_openai_url(base_url: str | None) -> bool:
    """Return whether ``base_url`` is OpenAI's own API, reached over https."""
    url = urlsplit(DEFAULT_BASE_URL if base_url is None else base_url)
    return url.scheme == "https" and url.hostname == "api.openai.com"


def _function(
    name: str, description: str, properties: dict[str, Any], required: list[str]
) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties,
                "required": required,
            },
        },
    }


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
    return _function(
        "computer",
        f"Control a {width}x{height} pixel screen. Coordinates are "
        "[x, y] in pixels from the top-left corner. Each action "
        "returns a screenshot of the result.",
        properties,
        ["action"],
    )


_BASH_FUNCTION = _function(
    "bash",
    "Run a shell command and return its output.",
    {"command": {"type": "string"}},
    ["command"],
)

_EDITOR_FUNCTION = _function(
    "str_replace_based_edit_tool",
    "View, create, or edit a text file.",
    {
        "command": {"type": "string", "enum": ["view", "create", "str_replace"]},
        "path": {"type": "string"},
        "file_text": {"type": "string"},
        "old_str": {"type": "string"},
        "new_str": {"type": "string"},
    },
    ["command", "path"],
)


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


def _argument_error(arguments: Any, schema: dict[str, Any]) -> str:
    """Return why ``arguments`` do not fit ``schema``, or "" when they do.

    Covers what the tools rely on: an object, with every required key, and
    text where text is declared. The tools report other bad values.
    """
    if not isinstance(arguments, dict):
        return "the arguments were not a JSON object"
    for key in schema["required"]:
        if arguments.get(key) is None:
            return f"the required argument {key!r} is missing"
    for key, declared in schema["properties"].items():
        value = arguments.get(key)
        if declared["type"] == "string" and not isinstance(value, (str, type(None))):
            return f"the argument {key!r} must be a string"
    return ""


def _parse_call(call: Any, schemas: dict[str, Any], cut_off: bool) -> _Block:
    """Translate one tool call, or say in the block why it must not run."""
    try:
        name = call["function"]["name"]
        arguments = call["function"].get("arguments")
        call_id = call.get("id")
    except (AttributeError, KeyError, TypeError) as e:
        raise ProviderError(f"Tool call names no function: {call!r:.200}") from e
    if not name or not isinstance(name, str):
        raise ProviderError(f"Tool call names no function: {call!r:.200}")

    error = ""
    if cut_off:
        # A server may close the JSON of a cut-off call, so arguments that
        # parse can still be half of what the model meant to send.
        error = "the reply was cut off at the output token limit"
    elif name not in schemas:
        error = f"no tool named {name!r} was offered"
    else:
        if not isinstance(arguments, dict):
            try:
                arguments = json.loads(arguments)
            except (TypeError, ValueError) as e:
                error = f"the arguments were not valid JSON ({e})"
        error = error or _argument_error(arguments, schemas[name])

    # Results are matched to calls by id, so a call without one gets one.
    call_id = str(call_id or f"call_{uuid.uuid4().hex}")
    if error:
        return InvalidToolUse(
            type="tool_use", id=call_id, name=name, error=f"Not run: {error}."
        )
    return _Block(type="tool_use", id=call_id, name=name, input=arguments)


def _parse_usage(usage: Any) -> _Usage | None:
    if not isinstance(usage, dict):
        return None
    tokens_in = usage.get("prompt_tokens")
    tokens_out = usage.get("completion_tokens")
    if not isinstance(tokens_in, int) or not isinstance(tokens_out, int):
        return None
    return _Usage(input_tokens=tokens_in, output_tokens=tokens_out)


def from_chat_response(payload: Any, tools: list[dict[str, Any]]) -> _Response:
    """Translate a Chat Completions reply into the loop's response shape.

    ``tools`` are the functions sent with the request; each call is checked
    against them. Raises ProviderError for a reply that is malformed,
    failed or empty.
    """
    try:
        choice = payload["choices"][0]
        message = choice["message"]
        content = message.get("content")
        refusal = message.get("refusal")
        calls = message.get("tool_calls") or []
        finish = choice.get("finish_reason") or "stop"
    except (AttributeError, KeyError, IndexError, TypeError) as e:
        raise ProviderError(f"Reply has no message: {payload!r:.200}") from e
    stop_reason = _STOP_REASONS.get(str(finish))
    if stop_reason is None:
        raise ProviderError(f"Reply ended with {finish!r}: {choice!r:.200}")
    if not isinstance(calls, list):
        raise ProviderError(f"Reply has malformed tool_calls: {choice!r:.200}")

    usage = _parse_usage(payload.get("usage"))
    text = refusal or content
    blocks = [_Block(type="text", text=str(text))] if text else []
    if refusal or stop_reason == "refusal":
        return _Response(blocks, usage, "refusal")

    if not calls and (finish == "tool_calls" or message.get("function_call")):
        raise ProviderError(f"Reply has no tool_calls to run: {choice!r:.200}")
    schemas = {t["function"]["name"]: t["function"]["parameters"] for t in tools}
    blocks.extend(_parse_call(call, schemas, finish == "length") for call in calls)
    if not blocks and finish != "length":
        raise ProviderError("Reply has neither text nor tool calls")
    return _Response(blocks, usage, stop_reason)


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


def _retry_delay(error: urllib.error.HTTPError, attempt: int) -> int | None:
    """Return the seconds to wait before another attempt; None to give up.

    ``Retry-After`` is used when it gives seconds. Its date form is rare
    and falls back to the fixed delay.
    """
    if error.code not in _RETRY_STATUSES or attempt >= len(_RETRY_DELAYS):
        return None
    asked = (error.headers.get("Retry-After") or "").strip()
    if not asked.isdecimal():
        return _RETRY_DELAYS[attempt]
    return int(asked) if int(asked) <= _MAX_RETRY_AFTER else None


def _fetch(request: urllib.request.Request, timeout: float) -> bytes:
    """Return the reply body, trying again on a rate limit or server error."""
    attempt = 0
    while True:
        try:
            with _opener().open(request, timeout=timeout) as response:
                body: bytes = response.read()
                return body
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:500]
            delay = _retry_delay(e, attempt)
            if delay is None:
                raise ProviderError(
                    f"HTTP {e.code} from {request.full_url}: {detail}"
                ) from e
        time.sleep(delay)
        attempt += 1


def _urllib_transport(
    url: str, headers: dict[str, str], body: bytes, timeout: float
) -> Any:
    try:
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        raw = _fetch(request, timeout)
    except (OSError, http.client.HTTPException) as e:
        raise ProviderError(f"Could not reach {url}: {e}") from e
    except ValueError:
        # http.client puts the whole header value, API key included, in the
        # text of this error. Neither the text nor the cause may get out.
        raise ProviderError(
            f"Could not send the request to {url}: bad URL or header"
        ) from None
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError as e:
        raise ProviderError(f"Reply from {url} is not JSON: {e}") from e


class OpenAICompatClient:
    """A client with the Anthropic SDK's ``beta.messages.create`` surface."""

    def __init__(
        self,
        api_key: str = "",
        base_url: str | None = None,
        timeout: float = 120.0,
        transport: Transport | None = None,
    ) -> None:
        self.api_key = api_key.strip()
        base_url = DEFAULT_BASE_URL if base_url is None else base_url
        self.base_url = base_url.rstrip("/")
        # OpenAI's reasoning models reject max_tokens. Many other servers
        # know only that name.
        self._token_limit_key = (
            "max_completion_tokens" if is_openai_url(base_url) else "max_tokens"
        )
        self.timeout = timeout
        self._transport = transport or _urllib_transport
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs: Any) -> _Response:
        body: dict[str, Any] = {
            "model": kwargs["model"],
            self._token_limit_key: kwargs.get("max_tokens", 4096),
            "messages": to_chat_messages(kwargs["messages"], kwargs.get("system")),
        }
        tools = to_chat_tools(kwargs.get("tools") or [])
        if tools:
            body["tools"] = tools
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            if not (self.api_key.isascii() and self.api_key.isprintable()):
                raise ProviderError("The API key has characters no header can carry")
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = self._transport(
            f"{self.base_url}/chat/completions",
            headers,
            json.dumps(body).encode("utf-8"),
            self.timeout,
        )
        return from_chat_response(payload, tools)
