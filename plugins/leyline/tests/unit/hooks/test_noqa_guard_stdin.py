"""Input-contract tests for noqa_guard: payload arrives on stdin.

Claude Code delivers the PreToolUse payload (including ``tool_name`` and
``tool_input``) as JSON on stdin. The hook previously read only the
non-existent ``CLAUDE_TOOL_*`` env vars, so it never inspected real edits
and silently allowed inline lint suppressions through.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[3] / "hooks" / "noqa_guard.py"

_LEGACY_ENV = ("CLAUDE_TOOL_NAME", "CLAUDE_TOOL_INPUT")


def _run_stdin(payload: dict):
    env = dict(os.environ)
    for key in _LEGACY_ENV:
        env.pop(key, None)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )


def test_blocks_noqa_edit_delivered_on_stdin():
    """GIVEN an Edit payload with an inline lint suppression in new_string
    WHEN the payload is delivered on stdin and the hook processes it
    THEN the hook exits 0 and the output contains a deny decision.
    AND permissionDecision equals 'deny'.
    """
    payload = {
        "tool_name": "Edit",
        "tool_input": {"new_string": "x = 1  # noqa\n"},
    }
    result = _run_stdin(payload)
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    decision = out.get("hookSpecificOutput", {}).get("permissionDecision")
    assert decision == "deny", f"expected deny, got {result.stdout!r}"


def test_allows_clean_edit_on_stdin():
    """GIVEN an Edit payload with clean new_string (no suppression directives)
    WHEN the payload is delivered on stdin and the hook processes it
    THEN the hook exits 0 and returns an empty JSON object.
    AND no permissionDecision field is present.
    """
    payload = {
        "tool_name": "Edit",
        "tool_input": {"new_string": "x = 1\n"},
    }
    result = _run_stdin(payload)
    assert result.returncode == 0, result.stderr
    assert out_is_empty(result.stdout)


def out_is_empty(stdout: str) -> bool:
    try:
        return json.loads(stdout) == {}
    except json.JSONDecodeError:
        return False


def test_isatty_raises_oserror_falls_back_to_env_vars(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GIVEN sys.stdin.isatty() raises OSError (e.g., the fd is not connected)
    WHEN _read_payload() is called
    THEN the OSError is caught and raw stays empty.
    AND the function falls back to CLAUDE_TOOL_NAME / CLAUDE_TOOL_INPUT env vars.
    AND the returned payload carries the values from those env vars.
    """
    spec = importlib.util.spec_from_file_location("_noqa_guard_isatty", HOOK)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    class _RaisingStdin:
        def isatty(self) -> bool:
            raise OSError("file descriptor is not connected")

    monkeypatch.setattr("sys.stdin", _RaisingStdin())
    monkeypatch.setenv("CLAUDE_TOOL_NAME", "Write")
    monkeypatch.setenv("CLAUDE_TOOL_INPUT", json.dumps({"content": "clean code"}))

    result = mod._read_payload()

    assert result["tool_name"] == "Write"
    assert result["tool_input"] == {"content": "clean code"}


def test_malformed_stdin_is_logged_and_fails_open():
    """GIVEN stdin contains bytes that are not valid JSON
    WHEN the hook processes them
    THEN the hook exits 0 and returns an empty JSON object (fail-open).
    AND stderr contains 'malformed stdin payload' so a disabled guard
        is distinguishable from an idle one.

    """
    env = dict(os.environ)
    for key in _LEGACY_ENV:
        env.pop(key, None)
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input="not json {{{",
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert out_is_empty(result.stdout)
    assert "malformed stdin payload" in result.stderr


def _decision(payload: dict) -> str | None:
    result = _run_stdin(payload)
    assert result.returncode == 0, result.stderr
    return (
        json.loads(result.stdout)
        .get("hookSpecificOutput", {})
        .get("permissionDecision")
    )


_EXISTING = "#![allow(dead_code)]\nmod pb;\n"


def test_edit_keeping_an_existing_suppression_is_allowed():
    """GIVEN an Edit whose old_string already carries a suppression
    WHEN new_string keeps it and adds an ordinary line
    THEN the hook allows the edit: it added no suppression.

    The guard used to scan new_string alone, so any edit touching a line
    near a pre-existing #![allow] was refused.
    """
    payload = {
        "tool_name": "Edit",
        "tool_input": {
            "old_string": _EXISTING,
            "new_string": _EXISTING + "pub use protocol::MAX;\n",
        },
    }
    assert _decision(payload) is None


def test_edit_adding_a_second_suppression_is_denied():
    """GIVEN an Edit that keeps one suppression and adds another
    THEN the added one is still refused.
    """
    payload = {
        "tool_name": "Edit",
        "tool_input": {
            "old_string": _EXISTING,
            "new_string": _EXISTING + "#![allow(unreachable_pub)]\n",
        },
    }
    assert _decision(payload) == "deny"


def test_write_over_a_file_that_already_has_the_suppression_is_allowed(tmp_path):
    """GIVEN a file on disk that already carries a suppression
    WHEN a Write replaces it with the same suppression plus new code
    THEN the hook allows it.

    A harness that sends whole-file content for an edit would otherwise
    be refused for every edit to such a file.
    """
    target = tmp_path / "lib.rs"
    target.write_text(_EXISTING)
    payload = {
        "tool_name": "Write",
        "tool_input": {
            "file_path": str(target),
            "content": _EXISTING + "pub use protocol::MAX;\n",
        },
    }
    assert _decision(payload) is None


def test_write_adding_a_suppression_to_an_existing_file_is_denied(tmp_path):
    target = tmp_path / "lib.rs"
    target.write_text("mod pb;\n")
    payload = {
        "tool_name": "Write",
        "tool_input": {"file_path": str(target), "content": _EXISTING},
    }
    assert _decision(payload) == "deny"


def test_write_creating_a_file_with_a_suppression_is_denied(tmp_path):
    payload = {
        "tool_name": "Write",
        "tool_input": {
            "file_path": str(tmp_path / "new.rs"),
            "content": _EXISTING,
        },
    }
    assert _decision(payload) == "deny"


def test_a_string_replacement_sent_under_write_compares_old_and_new(tmp_path):
    """GIVEN a Write payload carrying old_string/new_string and `path`

    Cursor's agent edits with StrReplace (`path`, `old_string`,
    `new_string`, seen in a 2026-12-04 transcript) and maps an Edit
    matcher to Write. The hook payload it sends was not captured, so the
    guard reads whichever fields are present rather than trusting the
    tool name.
    """
    target = tmp_path / "lib.rs"
    target.write_text(_EXISTING)
    payload = {
        "tool_name": "Write",
        "tool_input": {
            "path": str(target),
            "old_string": _EXISTING,
            "new_string": _EXISTING + "pub use protocol::MAX;\n",
        },
    }
    assert _decision(payload) is None
    payload["tool_input"]["new_string"] = _EXISTING + "#[allow(unused)]\n"
    assert _decision(payload) == "deny"


def test_write_content_with_a_path_key_reads_the_existing_file(tmp_path):
    target = tmp_path / "lib.rs"
    target.write_text(_EXISTING)
    payload = {
        "tool_name": "Write",
        "tool_input": {
            "path": str(target),
            "content": _EXISTING + "pub use protocol::MAX;\n",
        },
    }
    assert _decision(payload) is None


def test_blocks_a_suppression_added_by_one_multiedit_edit():
    """MultiEdit carries edits[], not new_string, so the guard let every
    suppression it added through. Each edit is now compared with its own
    old_string.
    """
    payload = {
        "tool_name": "MultiEdit",
        "tool_input": {
            "file_path": "/x.py",
            "edits": [
                {"old_string": "a = 1", "new_string": "a = 2"},
                {"old_string": "b = 1", "new_string": "b = 1  # noqa"},
            ],
        },
    }
    result = _run_stdin(payload)
    assert result.returncode == 0, result.stderr
    assert (
        json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    )


def test_allows_a_multiedit_that_keeps_an_existing_suppression():
    payload = {
        "tool_name": "MultiEdit",
        "tool_input": {
            "edits": [
                {
                    "old_string": "b = 1  # noqa\nc = 1",
                    "new_string": "b = 1  # noqa\nc = 2",
                },
            ],
        },
    }
    result = _run_stdin(payload)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {}
