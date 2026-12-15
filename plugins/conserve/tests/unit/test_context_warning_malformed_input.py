"""A malformed payload or environment must not crash the context hook.

The hook runs before every tool call, so an exception here surfaces as a
hook error on each one. Each case below once raised.
"""

from __future__ import annotations

import json
from io import StringIO

import pytest

DEFAULT_EMERGENCY = 0.80


def _run(module, monkeypatch, stdin: str) -> dict:
    monkeypatch.delenv("CLAUDE_CONTEXT_USAGE", raising=False)
    monkeypatch.setattr(module, "estimate_context_from_session", lambda *_: None)
    monkeypatch.setattr("sys.stdin", StringIO(stdin))
    captured = StringIO()
    monkeypatch.setattr("builtins.print", captured.write)
    assert module.main() == 0
    return json.loads(captured.getvalue())


@pytest.mark.unit
@pytest.mark.parametrize("value", ["abc", "", "nan", "1.5", "-0.2", "0"])
def test_a_bad_emergency_threshold_falls_back_to_the_default(
    context_warning_reloader, monkeypatch, value
) -> None:
    monkeypatch.setenv("CONSERVE_EMERGENCY_THRESHOLD", value)
    module = context_warning_reloader()
    assert module.EMERGENCY_THRESHOLD == DEFAULT_EMERGENCY


@pytest.mark.unit
def test_a_valid_emergency_threshold_is_kept(
    context_warning_reloader, monkeypatch
) -> None:
    monkeypatch.setenv("CONSERVE_EMERGENCY_THRESHOLD", "0.9")
    expected = 0.9
    assert context_warning_reloader().EMERGENCY_THRESHOLD == expected


@pytest.mark.unit
@pytest.mark.parametrize("stdin", ["[]", '"text"', "3", "null"])
def test_a_payload_that_is_not_an_object_yields_the_empty_response(
    context_warning_full_module, monkeypatch, stdin
) -> None:
    data = _run(context_warning_full_module, monkeypatch, stdin)
    assert data == {"hookSpecificOutput": {"hookEventName": "PreToolUse"}}


@pytest.mark.unit
def test_a_numeric_string_context_usage_is_read_as_a_number(
    context_warning_full_module, monkeypatch
) -> None:
    data = _run(context_warning_full_module, monkeypatch, '{"context_usage": "0.45"}')
    assert "WARNING" in data["hookSpecificOutput"]["additionalContext"]


@pytest.mark.unit
@pytest.mark.parametrize("usage", ['"high"', "[0.5]", "{}"])
def test_a_non_numeric_context_usage_yields_the_empty_response(
    context_warning_full_module, monkeypatch, usage
) -> None:
    data = _run(
        context_warning_full_module, monkeypatch, f'{{"context_usage": {usage}}}'
    )
    assert data == {"hookSpecificOutput": {"hookEventName": "PreToolUse"}}
