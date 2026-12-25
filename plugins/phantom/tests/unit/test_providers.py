"""Tests for phantom.providers - running the loop on any model.

Feature: Model-neutral computer use
    As a developer
    I want phantom to drive the desktop with any vision model
    So that computer use is not tied to one provider's API
"""

from __future__ import annotations

import email.message
import io
import json
import threading
import urllib.error
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock

import pytest

from phantom.display import ActionResult, DisplayConfig, DisplayToolkit
from phantom.loop import (
    LoopConfig,
    LoopHooks,
    LoopSetup,
    _execute_tool,
    build_tools,
    run_loop,
)
from phantom.providers import (
    DEFAULT_BASE_URL,
    PROVIDERS,
    InvalidToolUse,
    OpenAICompatClient,
    ProviderError,
    make_client,
)
from phantom.providers import openai_compat as oc


def _chat_reply(content=None, tool_calls=None, finish="stop", usage=None):
    message = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return {
        "choices": [{"message": message, "finish_reason": finish}],
        "usage": usage or {"prompt_tokens": 100, "completion_tokens": 20},
    }


def _call(call_id, name, arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def _functions(**config):
    """The functions the client sends, zoom included."""
    return oc.to_chat_tools(
        build_tools(
            LoopConfig(
                provider="openai-compatible", model="m", enable_zoom=True, **config
            ),
            DisplayConfig(),
        )
    )


def _parse(payload):
    return oc.from_chat_response(payload, _functions())


class _Recorder:
    """A transport that records requests and plays back scripted replies."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, url, headers, body, timeout):
        self.requests.append(
            {
                "url": url,
                "headers": headers,
                "body": json.loads(body),
                "timeout": timeout,
            }
        )
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


class TestToolTranslation:
    """Scenario: the loop's tools become plain functions."""

    def test_computer_tool_carries_screen_size_and_action_list(self):
        tools = build_tools(
            LoopConfig(provider="openai-compatible", model="gpt-x"),
            DisplayConfig(width=1280, height=800),
        )
        functions = oc.to_chat_tools(tools)
        names = [f["function"]["name"] for f in functions]
        assert names == ["computer", "str_replace_based_edit_tool", "bash"]
        computer = functions[0]["function"]
        assert "1280x800" in computer["description"]
        actions = computer["parameters"]["properties"]["action"]["enum"]
        assert "left_click" in actions
        assert "zoom" not in actions

    def test_zoom_is_offered_only_when_enabled(self):
        tools = build_tools(
            LoopConfig(provider="openai-compatible", model="gpt-x", enable_zoom=True),
            DisplayConfig(),
        )
        computer = oc.to_chat_tools(tools)[0]["function"]
        assert "zoom" in computer["parameters"]["properties"]["action"]["enum"]
        assert "region" in computer["parameters"]["properties"]

    def test_every_offered_action_has_a_display_handler(self):
        for action in oc.COMPUTER_ACTIONS + ["zoom"]:
            assert hasattr(DisplayToolkit, f"_do_{action}"), action

    def test_an_unknown_tool_is_an_error(self):
        with pytest.raises(ProviderError):
            oc.to_chat_tools([{"name": "teleport"}])

    def test_other_providers_skip_the_claude_toolset_check(self):
        """A Claude model name behind a compatible proxy must not raise."""
        tools = build_tools(
            LoopConfig(provider="openai-compatible", model="claude-opus-5-5"),
            DisplayConfig(),
        )
        assert tools[0]["name"] == "computer"


class TestMessageTranslation:
    """Scenario: the history becomes Chat Completions messages."""

    def test_system_and_task(self):
        chat = oc.to_chat_messages([{"role": "user", "content": "do it"}], "be careful")
        assert chat == [
            {"role": "system", "content": "be careful"},
            {"role": "user", "content": "do it"},
        ]

    def test_assistant_tool_use_becomes_tool_calls(self):
        chat = oc.to_chat_messages(
            [
                {
                    "role": "assistant",
                    "content": [
                        {"type": "text", "text": "Clicking"},
                        {
                            "type": "tool_use",
                            "id": "c1",
                            "name": "computer",
                            "input": {"action": "left_click", "coordinate": [3, 4]},
                        },
                    ],
                }
            ]
        )
        message = chat[0]
        assert message["content"] == "Clicking"
        call = message["tool_calls"][0]
        assert call["id"] == "c1"
        assert json.loads(call["function"]["arguments"])["coordinate"] == [3, 4]

    def test_assistant_without_text_or_calls(self):
        chat = oc.to_chat_messages([{"role": "assistant", "content": []}])
        assert chat == [{"role": "assistant", "content": None}]

    def test_screenshots_follow_the_tool_messages_as_one_user_image_message(self):
        chat = oc.to_chat_messages(
            [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "c1",
                            "content": [
                                {
                                    "type": "image",
                                    "source": {"type": "base64", "data": "AAA"},
                                },
                                {"type": "text", "text": "X=1, Y=2"},
                            ],
                        },
                        {
                            "type": "tool_result",
                            "tool_use_id": "c2",
                            "content": "boom",
                            "is_error": True,
                        },
                        {"type": "text", "text": "note"},
                    ],
                }
            ]
        )
        assert chat[0]["role"] == "tool"
        assert chat[0]["tool_call_id"] == "c1"
        assert "X=1, Y=2" in chat[0]["content"]
        assert "Screenshot attached" in chat[0]["content"]
        assert chat[1] == {
            "role": "tool",
            "tool_call_id": "c2",
            "content": "Error: boom",
        }
        assert chat[2] == {"role": "user", "content": "note"}
        image_message = chat[3]
        assert image_message["role"] == "user"
        url = image_message["content"][1]["image_url"]["url"]
        assert url == "data:image/png;base64,AAA"

    def test_an_image_with_no_data_adds_no_image_message(self):
        chat = oc.to_chat_messages(
            [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "c1",
                            "content": [{"type": "image", "source": {}}],
                        }
                    ],
                }
            ]
        )
        assert chat == [
            {"role": "tool", "tool_call_id": "c1", "content": "(no output)"}
        ]

    def test_an_empty_error_result_still_says_error(self):
        text, images = oc._tool_result_parts(
            {"type": "tool_result", "tool_use_id": "c", "content": [], "is_error": True}
        )
        assert text == "Error"
        assert images == []

    def test_an_empty_result_says_no_output(self):
        text, _ = oc._tool_result_parts({"tool_use_id": "c", "content": ""})
        assert text == "(no output)"


class TestResponseTranslation:
    """Scenario: a Chat Completions reply becomes the loop's response."""

    def test_text_and_tool_calls(self):
        response = _parse(
            _chat_reply(
                content="Looking",
                tool_calls=[_call("c1", "computer", '{"action": "screenshot"}')],
                finish="tool_calls",
            )
        )
        assert [b.type for b in response.content] == ["text", "tool_use"]
        assert response.content[1].input == {"action": "screenshot"}
        assert response.stop_reason == "tool_use"
        assert response.usage.input_tokens == 100
        assert response.content[0].model_dump() == {"type": "text", "text": "Looking"}
        assert response.content[1].model_dump()["id"] == "c1"

    @pytest.mark.parametrize(
        ("name", "raw", "why"),
        [
            ("bash", '{"command": "rm -rf build && ma', "not valid JSON"),
            ("bash", "", "not valid JSON"),
            ("bash", None, "not valid JSON"),
            ("bash", '["ls"]', "not a JSON object"),
            ("bash", "{}", "'command' is missing"),
            ("bash", '{"command": null}', "'command' is missing"),
            ("bash", '{"command": ["ls"]}', "'command' must be a string"),
            ("computer", '{"action": "type", "text": 5}', "'text' must be a string"),
            ("teleport", "{}", "no tool named 'teleport'"),
        ],
    )
    def test_arguments_that_do_not_fit_the_tool_make_an_invalid_call(
        self, name, raw, why
    ):
        block = _parse(_chat_reply(tool_calls=[_call("c1", name, raw)])).content[0]
        assert isinstance(block, InvalidToolUse)
        assert why in block.error
        assert block.model_dump() == {
            "type": "tool_use",
            "id": "c1",
            "name": name,
            "input": {},
        }

    @pytest.mark.parametrize(
        "raw",
        [
            {"action": "wait"},
            '{"action": "wait"}',
            '{"action": "wait", "text": null}',
        ],
    )
    def test_arguments_that_fit_the_tool_make_a_call(self, raw):
        block = _parse(_chat_reply(tool_calls=[_call("c1", "computer", raw)])).content[
            0
        ]
        assert not isinstance(block, InvalidToolUse)
        assert block.input["action"] == "wait"

    def test_a_call_in_a_cut_off_reply_is_invalid_even_when_it_parses(self):
        """A server may close the JSON of a call the token limit cut short."""
        response = _parse(
            _chat_reply(
                tool_calls=[_call("c1", "bash", '{"command": "rm -rf build"}')],
                finish="length",
            )
        )
        assert isinstance(response.content[0], InvalidToolUse)
        assert "output token limit" in response.content[0].error

    def test_calls_without_an_id_get_one_each(self):
        calls = [_call(i, "bash", '{"command": "ls"}') for i in (None, "", None)]
        del calls[2]["id"]
        ids = [b.id for b in _parse(_chat_reply(tool_calls=calls)).content]
        assert len(set(ids)) == 3
        assert all(ids) and "None" not in ids

    @pytest.mark.parametrize(
        ("finish", "stop"),
        [
            ("length", "max_tokens"),
            ("content_filter", "refusal"),
            ("stop", "end_turn"),
            (None, "end_turn"),
        ],
    )
    def test_finish_reasons_map_to_loop_stop_reasons(self, finish, stop):
        assert _parse(_chat_reply("x", finish=finish)).stop_reason == stop

    def test_a_refusal_field_is_a_refusal_and_runs_nothing(self):
        payload = _chat_reply(tool_calls=[_call("c1", "bash", '{"command": "ls"}')])
        payload["choices"][0]["message"]["refusal"] = "I cannot help"
        response = _parse(payload)
        assert response.stop_reason == "refusal"
        assert [b.text for b in response.content] == ["I cannot help"]

    def test_a_filtered_reply_runs_nothing(self):
        calls = [_call("c1", "bash", '{"command": "ls"}')]
        response = _parse(_chat_reply(tool_calls=calls, finish="content_filter"))
        assert response.stop_reason == "refusal"
        assert response.content == []

    def test_a_reply_cut_off_before_any_output_is_max_tokens(self):
        response = _parse(_chat_reply(finish="length"))
        assert response.stop_reason == "max_tokens"

    @pytest.mark.parametrize(
        "payload",
        [
            None,
            [],
            {"error": "nope"},
            {"choices": []},
            {"choices": [None]},
            {"choices": [{"message": None}]},
            _chat_reply("x", tool_calls={"id": "c1"}),
            _chat_reply(tool_calls=[None]),
            _chat_reply(tool_calls=[{"id": "c1", "function": None}]),
            _chat_reply(tool_calls=[{"id": "c1", "function": {"arguments": "{}"}}]),
            _chat_reply(tool_calls=[_call("c1", None, "{}")]),
            _chat_reply("partial", finish="error"),
            _chat_reply("partial", finish={"reason": "error"}),
            _chat_reply("Clicking", finish="tool_calls"),
            _chat_reply(None),
            _chat_reply(""),
            {
                "choices": [
                    {
                        "message": {"content": "x", "function_call": {"name": "bash"}},
                        "finish_reason": "stop",
                    }
                ]
            },
        ],
    )
    def test_a_malformed_failed_or_empty_reply_is_a_provider_error(self, payload):
        with pytest.raises(ProviderError):
            _parse(payload)

    @pytest.mark.parametrize(
        "usage",
        [None, "many", {}, {"prompt_tokens": 5}, {"prompt_tokens": "5"}],
    )
    def test_usage_without_both_counts_is_missing(self, usage):
        payload = _chat_reply("x")
        payload["usage"] = usage
        assert _parse(payload).usage is None


class _ShellRecorder:
    """Stands in for ``phantom.display._run`` and keeps each command line."""

    def __init__(self):
        self.lines = []

    def __call__(self, cmd, check=True):
        self.lines.append(" ".join(cmd))
        return MagicMock(stdout="X=1\nY=2")


class TestSchemasMatchTheExecutor:
    """Scenario: a model that follows the schema gets the action it asked for.

    Each call is built from the keys the schema offers, then run by the
    real executor, so a key the executor does not read fails here.
    """

    @staticmethod
    def _schema(name):
        functions = {f["function"]["name"]: f["function"] for f in _functions()}
        return functions[name]["parameters"]

    def _run(self, name, display=None, **values):
        """Run ``name`` with those of ``values`` its schema offers."""
        schema = self._schema(name)
        arguments = {k: v for k, v in values.items() if k in schema["properties"]}
        assert oc._argument_error(arguments, schema) == ""
        return _execute_tool(name, arguments, "c1", display or MagicMock())

    def test_bash(self):
        assert self._run("bash", command="echo ran")["content"] == "ran\n"

    def test_editor(self, tmp_path):
        target = tmp_path / "f.txt"
        values = {
            "path": str(target),
            "file_text": "old",
            "old_str": "old",
            "new_str": "new",
        }
        for command, expected in [
            ("create", "old"),
            ("str_replace", "new"),
            ("view", "new"),
        ]:
            result = self._run("str_replace_based_edit_tool", command=command, **values)
            assert "is_error" not in result
            assert target.read_text() == expected
        offered = self._schema("str_replace_based_edit_tool")
        assert set(offered["properties"]["command"]["enum"]) == {
            "create",
            "str_replace",
            "view",
        }

    @pytest.mark.parametrize(
        ("action", "expected"),
        [
            ("screenshot", "scrot -o "),
            ("left_click", "xdotool mousemove 30 40 click --repeat 1 1"),
            ("right_click", "xdotool mousemove 30 40 click --repeat 1 3"),
            ("middle_click", "xdotool mousemove 30 40 click --repeat 1 2"),
            ("double_click", "xdotool mousemove 30 40 click --repeat 2 1"),
            ("triple_click", "xdotool mousemove 30 40 click --repeat 3 1"),
            ("mouse_move", "xdotool mousemove 30 40"),
            ("cursor_position", "xdotool getmouselocation"),
            ("left_click_drag", "xdotool mousemove 10 20"),
            ("left_mouse_down", "xdotool mousemove 30 40"),
            ("left_mouse_up", "xdotool mousemove 30 40"),
            ("type", "xdotool type --clearmodifiers -- shift"),
            ("key", "xdotool key shift"),
            ("hold_key", "xdotool keydown shift"),
            ("scroll", "xdotool click --repeat 7 4"),
            ("wait", None),
            ("zoom", "scrot -o -a 1,2,10,20"),
        ],
    )
    def test_computer(self, monkeypatch, action, expected):
        shell = _ShellRecorder()
        sleeps = []
        monkeypatch.setattr("phantom.display._run", shell)
        monkeypatch.setattr("phantom.display._check_command", lambda name: True)
        monkeypatch.setattr("phantom.display.time.sleep", sleeps.append)
        result = self._run(
            "computer",
            DisplayToolkit(config=DisplayConfig(action_delay_ms=0)),
            action=action,
            coordinate=[30, 40],
            start_coordinate=[10, 20],
            text="shift",
            scroll_direction="up",
            scroll_amount=7,
            duration=2.5,
            region=[1, 2, 11, 22],
        )
        assert "is_error" not in result
        if expected:
            assert any(line.startswith(expected) for line in shell.lines)
        if action in ("wait", "hold_key"):
            assert 2.5 in sleeps

    def test_every_offered_action_is_run_above(self):
        offered = self._schema("computer")["properties"]["action"]["enum"]
        marks = type(self).test_computer.pytestmark
        assert {case[0] for case in marks[0].args[1]} == set(offered)

    def test_every_scroll_direction_uses_its_own_button(self, monkeypatch):
        shell = _ShellRecorder()
        monkeypatch.setattr("phantom.display._run", shell)
        monkeypatch.setattr("phantom.display._check_command", lambda name: True)
        directions = self._schema("computer")["properties"]["scroll_direction"]["enum"]
        for direction in directions:
            self._run(
                "computer",
                DisplayToolkit(config=DisplayConfig(action_delay_ms=0)),
                action="scroll",
                coordinate=[1, 1],
                scroll_direction=direction,
                scroll_amount=1,
            )
        clicks = [ln[-1] for ln in shell.lines if ln.startswith("xdotool click")]
        assert dict(zip(directions, clicks)) == {
            "up": "4",
            "down": "5",
            "left": "6",
            "right": "7",
        }


class TestClient:
    """Scenario: the client posts to the configured endpoint."""

    def test_request_shape(self):
        transport = _Recorder(_chat_reply("done"))
        client = OpenAICompatClient(
            api_key="k", base_url="http://localhost:11434/v1/", transport=transport
        )
        tools = build_tools(
            LoopConfig(provider="openai-compatible", model="llava"), DisplayConfig()
        )
        client.beta.messages.create(
            model="llava",
            max_tokens=99,
            messages=[{"role": "user", "content": "hi"}],
            tools=tools,
            betas=["ignored"],
            thinking={"type": "enabled"},
            system="sys",
        )
        request = transport.requests[0]
        assert request["url"] == "http://localhost:11434/v1/chat/completions"
        assert request["headers"]["Authorization"] == "Bearer k"
        body = request["body"]
        assert body["model"] == "llava"
        assert body["max_tokens"] == 99
        assert body["messages"][0] == {"role": "system", "content": "sys"}
        assert "betas" not in body and "thinking" not in body
        assert len(body["tools"]) == 3

    def test_no_key_sends_no_authorization_and_no_tools_sends_none(self):
        transport = _Recorder(_chat_reply("done"))
        client = OpenAICompatClient(transport=transport)
        client.create(model="m", messages=[{"role": "user", "content": "hi"}])
        request = transport.requests[0]
        assert request["url"] == f"{DEFAULT_BASE_URL}/chat/completions"
        assert "Authorization" not in request["headers"]
        assert "tools" not in request["body"]

    @pytest.mark.parametrize(
        ("base_url", "sent", "not_sent"),
        [
            (None, "max_completion_tokens", "max_tokens"),
            ("https://api.openai.com/v1/", "max_completion_tokens", "max_tokens"),
            ("http://localhost:11434/v1", "max_tokens", "max_completion_tokens"),
            ("https://api.openai.com.evil.example/v1", "max_tokens", "max_completion"),
        ],
    )
    def test_openai_gets_the_new_name_of_the_token_limit(
        self, base_url, sent, not_sent
    ):
        """OpenAI documents max_tokens as incompatible with o-series models."""
        transport = _Recorder(_chat_reply("done"))
        client = OpenAICompatClient(base_url=base_url, transport=transport)
        client.create(model="m", max_tokens=99, messages=[])
        body = transport.requests[0]["body"]
        assert body[sent] == 99
        assert not_sent not in body

    def test_a_key_is_sent_without_the_whitespace_around_it(self):
        """A CRLF .env file leaves a carriage return on the key."""
        transport = _Recorder(_chat_reply("done"))
        OpenAICompatClient(api_key="k\r\n", transport=transport).create(
            model="m", messages=[]
        )
        assert transport.requests[0]["headers"]["Authorization"] == "Bearer k"

    @pytest.mark.parametrize("key", ["dummy\rsecret", "dummy\nsecret", "dummy\u2019"])
    def test_a_key_no_header_can_carry_is_refused_without_naming_it(self, key):
        client = OpenAICompatClient(api_key=key, base_url="http://127.0.0.1:9/v1")
        with pytest.raises(ProviderError, match="API key") as caught:
            client.create(model="m", messages=[])
        assert "dummy" not in str(caught.value)

    def test_an_empty_base_url_does_not_mean_openai(self):
        """An unset shell variable must not send screenshots to OpenAI."""
        assert OpenAICompatClient(base_url="").base_url == ""


class TestUrllibTransport:
    """Scenario: network failures become ProviderError."""

    @pytest.fixture(autouse=True)
    def _no_waiting(self, monkeypatch):
        monkeypatch.setattr(oc.time, "sleep", lambda seconds: None)

    def test_a_header_error_does_not_carry_the_header(self):
        """http.client puts the header value in its message."""
        with pytest.raises(ProviderError) as caught:
            oc._urllib_transport(
                "http://127.0.0.1:9/v1", {"Authorization": "Bearer dummy\r"}, b"{}", 1.0
            )
        assert "dummy" not in str(caught.value)
        assert caught.value.__cause__ is None
        assert caught.value.__suppress_context__

    @pytest.mark.parametrize(
        "url", ["localhost/v1", "/chat/completions", "http://[/v1"]
    )
    def test_a_url_that_cannot_be_requested_is_a_provider_error(self, url):
        with pytest.raises(ProviderError):
            oc._urllib_transport(url, {}, b"{}", 1.0)

    def test_success_returns_parsed_json(self, monkeypatch):
        class _Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        monkeypatch.setattr(
            oc.urllib.request.OpenerDirector,
            "open",
            lambda self, req, timeout: _Resp(b'{"ok": 1}'),
        )
        assert oc._urllib_transport("http://x", {}, b"{}", 1.0) == {"ok": 1}

    @pytest.mark.parametrize(
        "error",
        [
            urllib.error.HTTPError(
                "http://x", 429, "slow", email.message.Message(), io.BytesIO(b"rate")
            ),
            urllib.error.URLError("refused"),
            TimeoutError("late"),
        ],
    )
    def test_failures_raise_provider_error(self, monkeypatch, error):
        def fail(self, req, timeout):
            raise error

        monkeypatch.setattr(oc.urllib.request.OpenerDirector, "open", fail)
        with pytest.raises(ProviderError):
            oc._urllib_transport("http://x", {}, b"{}", 1.0)

    def test_a_non_json_reply_raises_provider_error(self, monkeypatch):
        class _Resp(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        monkeypatch.setattr(
            oc.urllib.request.OpenerDirector,
            "open",
            lambda self, req, timeout: _Resp(b"<html>"),
        )
        with pytest.raises(ProviderError):
            oc._urllib_transport("http://x", {}, b"{}", 1.0)


class TestMakeClient:
    """Scenario: the provider name picks the client."""

    def test_names(self):
        assert PROVIDERS == ("anthropic", "openai-compatible")

    def test_openai_compatible(self):
        client = make_client("openai-compatible", "k", "http://h/v1")
        assert isinstance(client, OpenAICompatClient)
        assert client.base_url == "http://h/v1"

    def test_anthropic_with_and_without_base_url(self, monkeypatch):
        seen = []
        monkeypatch.setattr(
            "anthropic.Anthropic", lambda **kwargs: seen.append(kwargs) or "client"
        )
        assert make_client("anthropic", "k") == "client"
        make_client("anthropic", "k", "http://proxy")
        assert seen == [{"api_key": "k"}, {"api_key": "k", "base_url": "http://proxy"}]

    def test_unknown_provider(self):
        with pytest.raises(ValueError, match="Unknown provider"):
            make_client("nope", "k")


class TestRunLoopOnAnotherProvider:
    """Scenario: the whole loop runs on an OpenAI-compatible model."""

    def _display(self):
        display = MagicMock(spec=DisplayToolkit)
        display.execute.return_value = ActionResult(success=True)
        display.take_screenshot.return_value = ActionResult(
            success=True, screenshot_b64="frame"
        )
        return display

    def _run(self, monkeypatch, transport, hooks=None, **config):
        monkeypatch.setattr(
            "phantom.providers.OpenAICompatClient",
            lambda api_key, base_url: OpenAICompatClient(
                api_key, base_url, transport=transport
            ),
        )
        display = self._display()
        result = run_loop(
            "click the button",
            api_key="",
            setup=LoopSetup(
                loop_config=LoopConfig(
                    provider="openai-compatible",
                    model="gpt-x",
                    base_url="http://h/v1",
                    **config,
                ),
                toolkit=display,
            ),
            hooks=hooks,
        )
        return result, display

    def test_click_then_finish(self, monkeypatch):
        transport = _Recorder(
            _chat_reply(
                tool_calls=[
                    _call(
                        "c1",
                        "computer",
                        '{"action": "left_click", "coordinate": [5, 6]}',
                    )
                ],
                finish="tool_calls",
            ),
            _chat_reply("Clicked it"),
        )
        result, display = self._run(monkeypatch, transport)
        assert result.stopped_reason == "completed"
        assert result.final_text == "Clicked it"
        assert [r["url"] for r in transport.requests] == [
            "http://h/v1/chat/completions"
        ] * 2
        display.execute.assert_called_once_with(
            {"action": "left_click", "coordinate": [5, 6]}
        )
        second = transport.requests[1]["body"]["messages"]
        assert second[-2]["role"] == "tool"
        assert second[-1]["content"][1]["image_url"]["url"].endswith("frame")

    def test_a_provider_error_stops_the_run_and_keeps_the_history(self, monkeypatch):
        transport = _Recorder(ProviderError("HTTP 500"))
        result, _display = self._run(monkeypatch, transport)
        assert result.stopped_reason == "api_error"
        assert "HTTP 500" in result.error

    def test_a_cut_off_command_is_not_run_and_the_run_goes_on(self, monkeypatch):
        """Read as {}, it ran as an empty command that reported success."""
        transport = _Recorder(
            _chat_reply(
                tool_calls=[_call("c1", "bash", '{"command": "rm -rf build && ma')],
                finish="tool_calls",
            ),
            _chat_reply("Sorry, giving up"),
        )
        asked = MagicMock(return_value=True)
        run = MagicMock()
        monkeypatch.setattr("phantom.loop.subprocess.run", run)
        result, _display = self._run(
            monkeypatch, transport, hooks=LoopHooks(confirm_callback=asked)
        )
        run.assert_not_called()
        asked.assert_not_called()
        assert result.actions_taken == 0
        assert result.stopped_reason == "completed"
        answer = result.messages[2]["content"][0]
        assert answer["tool_use_id"] == "c1"
        assert answer["is_error"] is True
        assert "not valid JSON" in answer["content"]
        sent = transport.requests[1]["body"]["messages"][-1]
        assert sent["role"] == "tool"
        assert "not valid JSON" in sent["content"]

    def test_a_withheld_shell_does_not_run(self, monkeypatch):
        transport = _Recorder(
            _chat_reply(tool_calls=[_call("c1", "bash", '{"command": "ls"}')]),
            _chat_reply("ok"),
        )
        result, _display = self._run(monkeypatch, transport, include_bash=False)
        assert result.actions_taken == 0
        assert "no tool named 'bash'" in result.messages[2]["content"][0]["content"]

    def test_a_broken_reply_keeps_the_history_and_the_cost(self, monkeypatch):
        transport = _Recorder(
            _chat_reply(tool_calls=[_call("c1", "computer", '{"action": "wait"}')]),
            {"choices": [{"message": None}]},
        )
        result, _display = self._run(monkeypatch, transport)
        assert result.stopped_reason == "api_error"
        assert len(result.messages) == 3
        assert "100" in result.cost_summary

    def test_a_budget_stops_a_provider_that_reports_no_usage(self, monkeypatch):
        reply = _chat_reply(tool_calls=[_call("c1", "computer", '{"action": "wait"}')])
        del reply["usage"]
        result, display = self._run(monkeypatch, _Recorder(reply), budget_usd=5.0)
        assert result.stopped_reason == "budget_exceeded"
        assert "no token usage" in result.error
        assert display.execute.call_count == 1

    def test_no_usage_is_fine_without_a_budget(self, monkeypatch):
        reply = _chat_reply("done")
        del reply["usage"]
        result, _display = self._run(monkeypatch, _Recorder(reply))
        assert result.stopped_reason == "completed"


class TestLoopConfigChecks:
    """Scenario: a configuration that cannot work is refused when built."""

    @pytest.mark.parametrize(
        ("config", "why"),
        [
            ({"provider": "openai-compatible"}, "needs its own model"),
            (
                {"provider": "openai-compatible", "model": "m", "thinking_budget": 9},
                "takes no thinking budget",
            ),
            ({"base_url": ""}, "base URL"),
            ({"base_url": "localhost:11434/v1"}, "base URL"),
            ({"base_url": "file:///etc/passwd"}, "base URL"),
        ],
    )
    def test_refused(self, config, why):
        with pytest.raises(ValueError, match=why):
            LoopConfig(**config)

    def test_anthropic_takes_a_thinking_budget(self):
        assert LoopConfig(thinking_budget=1024).thinking_budget == 1024


@pytest.mark.parametrize("command", ["echo a\0b", "echo \ud800"])
def test_a_command_the_system_cannot_take_goes_back_to_the_model(command):
    result = _execute_tool("bash", {"command": command}, "c1", MagicMock())
    assert result["is_error"] is True
    assert "Could not run the command" in result["content"]


def test_command_output_that_is_not_utf8_is_returned():
    result = _execute_tool("bash", {"command": r"printf 'a\377b'"}, "c1", MagicMock())
    assert result["content"] == "a\ufffdb"


def test_loop_config_defaults_stay_on_anthropic():
    config = LoopConfig()
    assert config.provider == "anthropic"
    assert config.base_url is None


@contextmanager
def _server(respond):
    """Serve ``respond(handler)`` on a loopback port; yield (url, requests)."""
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            requests.append((self.path, self.headers.get("Authorization")))
            respond(self, len(requests))

        do_GET = do_POST

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", requests
        finally:
            server.shutdown()
            thread.join()


def _send(handler, status, body=b'{"ok": 1}', **headers):
    handler.send_response(status)
    for name, value in headers.items():
        handler.send_header(name.replace("_", "-"), value)
    handler.end_headers()
    handler.wfile.write(body)


class TestTransportAgainstAServer:
    """Scenario: the transport meets a real server's answers."""

    @pytest.fixture(autouse=True)
    def sleeps(self, monkeypatch):
        waited: list = []
        monkeypatch.setattr(oc.time, "sleep", waited.append)
        return waited

    def test_a_redirect_is_not_followed_with_the_key(self):
        def respond(handler, count):
            if count == 1:
                _send(handler, 302, Location="/elsewhere")
            else:
                _send(handler, 200)

        with (
            _server(respond) as (url, requests),
            pytest.raises(ProviderError, match="HTTP 302"),
        ):
            oc._urllib_transport(
                f"{url}/v1", {"Authorization": "Bearer dummy"}, b"{}", 5
            )
        assert requests == [("/v1", "Bearer dummy")]

    @pytest.mark.parametrize("status", [200, 400])
    def test_a_connection_dropped_mid_body_is_a_provider_error(self, status):
        def respond(handler, count):
            _send(handler, status, b"{", Content_Length="100")

        with (
            _server(respond) as (url, _requests),
            pytest.raises(ProviderError, match="Could not reach"),
        ):
            oc._urllib_transport(url, {}, b"{}", 5)

    @pytest.mark.parametrize("status", [429, 503])
    def test_a_rate_limit_or_server_error_is_tried_again(self, status, sleeps):
        def respond(handler, count):
            _send(handler, status if count == 1 else 200)

        with _server(respond) as (url, requests):
            assert oc._urllib_transport(url, {}, b"{}", 5) == {"ok": 1}
        assert len(requests) == 2
        assert sleeps == [1]

    def test_retry_after_sets_the_wait(self, sleeps):
        def respond(handler, count):
            if count == 1:
                _send(handler, 429, Retry_After="17")
            else:
                _send(handler, 200)

        with _server(respond) as (url, _requests):
            oc._urllib_transport(url, {}, b"{}", 5)
        assert sleeps == [17]

    @pytest.mark.parametrize(
        ("status", "retry_after", "attempts"),
        [(503, "0", 3), (429, "3600", 1), (400, "0", 1), (401, "0", 1)],
    )
    def test_attempts_are_bounded(self, status, retry_after, attempts):
        def respond(handler, count):
            _send(handler, status, b"why", Retry_After=retry_after)

        with (
            _server(respond) as (url, requests),
            pytest.raises(ProviderError, match=f"HTTP {status} .*why"),
        ):
            oc._urllib_transport(url, {}, b"{}", 5)
        assert len(requests) == attempts


class TestTransportSchemes:
    """The base URL comes from a flag, so it must not reach a local file."""

    def test_a_file_url_is_refused(self, tmp_path):
        secret = tmp_path / "secret.json"
        secret.write_text('{"token": "x"}')
        with pytest.raises(ProviderError, match="Could not reach"):
            oc._urllib_transport(secret.as_uri(), {}, b"{}", 5)

    def test_a_local_http_server_is_reached(self):
        """Ollama and other local servers speak plain http."""

        class Echo(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        with HTTPServer(("127.0.0.1", 0), Echo) as server:
            threading.Thread(target=server.handle_request, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/chat/completions"
            assert oc._urllib_transport(url, {}, b'{"ok": 1}', 5) == {"ok": 1}
