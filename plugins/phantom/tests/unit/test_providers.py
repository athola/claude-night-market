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
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import MagicMock

import pytest

from phantom.display import ActionResult, DisplayConfig, DisplayToolkit
from phantom.loop import LoopConfig, LoopSetup, build_tools, run_loop
from phantom.providers import (
    DEFAULT_BASE_URL,
    PROVIDERS,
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
        response = oc.from_chat_response(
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
        ("raw", "expected"),
        [
            ("not json", {}),
            ('["a"]', {}),
            ({"action": "wait"}, {"action": "wait"}),
            (None, {}),
        ],
    )
    def test_arguments_that_are_not_an_object_become_empty(self, raw, expected):
        response = oc.from_chat_response(
            _chat_reply(tool_calls=[_call("c1", "computer", raw)])
        )
        assert response.content[0].input == expected

    @pytest.mark.parametrize(
        ("finish", "stop"),
        [
            ("length", "max_tokens"),
            ("content_filter", "refusal"),
            ("stop", "end_turn"),
            ("other", "other"),
        ],
    )
    def test_finish_reasons_map_to_loop_stop_reasons(self, finish, stop):
        assert (
            oc.from_chat_response(_chat_reply("x", finish=finish)).stop_reason == stop
        )

    def test_a_reply_without_choices_is_a_provider_error(self):
        with pytest.raises(ProviderError):
            oc.from_chat_response({"error": "nope"})

    def test_missing_usage_counts_zero(self):
        payload = _chat_reply("x")
        payload["usage"] = None
        assert oc.from_chat_response(payload).usage.output_tokens == 0


class TestClient:
    """Scenario: the client posts to the configured endpoint."""

    def test_request_shape(self):
        transport = _Recorder(_chat_reply("done"))
        client = OpenAICompatClient(
            api_key="k", base_url="http://localhost:11434/v1/", transport=transport
        )
        tools = build_tools(LoopConfig(provider="openai-compatible"), DisplayConfig())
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


class TestUrllibTransport:
    """Scenario: network failures become ProviderError."""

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

    def _run(self, monkeypatch, transport):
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
                    provider="openai-compatible", model="gpt-x", base_url="http://h/v1"
                ),
                toolkit=display,
            ),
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


def test_loop_config_defaults_stay_on_anthropic():
    config = LoopConfig()
    assert config.provider == "anthropic"
    assert config.base_url is None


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
