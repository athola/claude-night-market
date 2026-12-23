"""Tests for vow_bounded_reads hook.

Feature: Warn when discovery read budget is exceeded.

As a Night Market Flow vow enforcement system
I want to count consecutive Read/Grep calls in a session
So that the bounded-discovery-reads vow is tracked and enforced.
"""

from __future__ import annotations

import errno
import importlib.util
import json
import os
import os as _os
import stat
import sys
import threading
import time
import time as _time
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest


def _vow_utils(hook_module):
    """Return the vow_utils instance the hook imported its lock helpers from.

    The flock seam is there, so a patch on another copy changes nothing.
    """
    return sys.modules[hook_module.lock_fd.__module__]


@pytest.fixture
def hook_module():
    """Import vow_bounded_reads via importlib (hook is a standalone script)."""
    hooks_path = Path(__file__).resolve().parents[3] / "hooks"
    module_path = hooks_path / "vow_bounded_reads.py"
    spec = importlib.util.spec_from_file_location("vow_bounded_reads", module_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["vow_bounded_reads"] = mod
    spec.loader.exec_module(mod)
    return mod


def _make_input(tool_name="Read", session_id="test-session-abc"):
    payload = {
        "tool_name": tool_name,
        "session_id": session_id,
        "tool_input": {"file_path": "/some/file.py"},
    }
    return json.dumps(payload)


def _seed_counter(path: Path, count: int) -> None:
    """Put *count* in the counter file at *path* with the hook's own perms.

    Test-only state setup. The hook itself reaches the counter through
    ``_atomic_increment``; seeding does not go through production code so
    that a broken increment cannot hide behind a broken setup.
    """
    path.write_text(json.dumps({"count": count}), encoding="utf-8")
    path.chmod(0o600)


def _counter_value(path: Path) -> int:
    """Return the counter at *path*, or 0 when it is missing or corrupt.

    Mirrors the fail-safe the hook applies when it reads the file.
    """
    try:
        return int(json.loads(path.read_text(encoding="utf-8"))["count"])
    except (OSError, ValueError, KeyError, TypeError):
        return 0


class TestTheHookExportsOnlyTheLockedCounterPath:
    """Feature: one counter write path, and it is the locked one.

    As a maintainer reading the hook
    I want no unlocked read-modify-write helper beside the locked one
    So that nobody wires the racy pair back into the hook by mistake.
    """

    @pytest.mark.unit
    def test_unlocked_counter_helpers_are_gone(self, hook_module):
        """
        Scenario: the hook module carries no unlocked counter helpers
        Given the hook increments under an exclusive flock
        Then _read_counter and _write_counter are absent from the module
        """
        leftovers = [
            name
            for name in ("_read_counter", "_write_counter")
            if hasattr(hook_module, name)
        ]
        assert not leftovers, (
            f"{leftovers} are reachable only from tests. Seed counter state with "
            "_seed_counter and read it with _counter_value instead."
        )

    @pytest.mark.unit
    def test_atomic_increment_is_the_live_write_path(self, hook_module):
        """
        Scenario: the locked helper is what the module still offers
        Then _atomic_increment is present and callable
        """
        assert callable(hook_module._atomic_increment)


class TestCounterFilePath:
    """Feature: Counter file path uses session ID.

    As the hook
    I want a per-session counter file
    So that reads are tracked independently per session.
    """

    @pytest.mark.unit
    def test_counter_file_uses_session_id(self, hook_module, tmp_path):
        """
        Scenario: Counter path includes session ID
        Given a session ID
        When _counter_path is called
        Then the returned path contains the session ID
        """
        path = hook_module._counter_path("my-session-123")
        assert "my-session-123" in str(path)

    @pytest.mark.unit
    def test_counter_file_in_private_tmp_subdir(self, hook_module):
        """
        Scenario: Counter file is in a private per-user temp subdir
        Given any session ID
        When _counter_path is called
        Then the path sits inside an imbue-vow-state-<uid> directory so
        another user cannot plant a symlink at it (CWE-59 defense)
        """
        path = hook_module._counter_path("some-session")
        assert "imbue-vow-state" in str(path.parent.name)
        assert (path.parent.stat().st_mode & 0o777) == 0o700

    @pytest.mark.unit
    def test_counter_path_fallback_when_no_session(self, hook_module):
        """
        Scenario: Counter path falls back gracefully with empty session
        Given an empty session ID
        When _counter_path is called
        Then a valid path is still returned
        """
        path = hook_module._counter_path("")
        assert path.name == "vow_read_counter_default.json"

    @pytest.mark.unit
    def test_counter_path_stays_in_the_private_dir_for_a_hostile_id(self, hook_module):
        """
        Scenario: A session id carrying path separators cannot escape
        Given a session id from hook stdin with forward and back slashes
        When _counter_path is called
        Then the file sits in the same private dir as any other counter
        """
        private_dir = hook_module._counter_path("plain").parent
        for hostile in ("../../etc/x", "a\\..\\b"):
            path = hook_module._counter_path(hostile)
            assert path.parent == private_dir
            assert "/" not in path.name
            assert "\\" not in path.name

    @pytest.mark.unit
    def test_counter_path_caps_a_long_session_id(self, hook_module):
        """A 1000-char id keeps the filename under the 255-byte name limit."""
        path = hook_module._counter_path("s" * 1000)
        assert path.name == f"vow_read_counter_{'s' * 200}.json"


class TestReadWriteCounter:
    """Feature: Counter persistence in JSON file.

    As the hook
    I want to read and write the counter atomically
    So that consecutive reads across tool calls are counted.
    """

    @pytest.mark.unit
    def test_counter_starts_at_zero_when_file_missing(self, hook_module, tmp_path):
        """
        Scenario: Counter starts at zero when file missing
        Given no counter file exists
        When _atomic_increment is called
        Then the first read of the session counts as 1
        """
        path = tmp_path / "vow_read_counter_none.json"
        assert hook_module._atomic_increment(path) == 1

    @pytest.mark.unit
    def test_increment_reads_back_the_persisted_value(self, hook_module, tmp_path):
        """
        Scenario: Persisted counter value is read back correctly
        Given a counter file holding 7
        When _atomic_increment is called
        Then it returns 8 and the file holds 8
        """
        path = tmp_path / "vow_read_counter_test.json"
        _seed_counter(path, 7)
        assert hook_module._atomic_increment(path) == 8
        assert _counter_value(path) == 8

    @pytest.mark.unit
    def test_corrupt_counter_file_is_treated_as_zero(self, hook_module, tmp_path):
        """
        Scenario: Corrupt counter file treated as zero (fail-safe)
        Given a counter file with invalid JSON
        When _atomic_increment is called
        Then it restarts at 1 without raising
        """
        path = tmp_path / "vow_read_counter_bad.json"
        path.write_text("not valid json")
        assert hook_module._atomic_increment(path) == 1

    @pytest.mark.unit
    def test_increment_uses_restrictive_permissions(self, hook_module, tmp_path):
        """
        Scenario: Counter file is not world-readable on shared systems
        Given a fresh increment of the counter
        When the file is inspected
        Then its mode is 0o600 (owner read/write only)
        """
        path = tmp_path / "vow_read_counter_perms.json"
        hook_module._atomic_increment(path)
        assert path.exists()
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == 0o600, f"expected 0o600, got {oct(mode)}"

    @pytest.mark.unit
    def test_increment_restricts_perms_on_existing_file(self, hook_module, tmp_path):
        """
        Scenario: Incrementing an existing counter retains 0o600 perms
        Given a pre-existing counter file with permissive perms
        When _atomic_increment is called
        Then the resulting file is still 0o600
        """
        path = tmp_path / "vow_read_counter_rewrite.json"
        path.write_text('{"count": 1}')
        path.chmod(0o644)
        hook_module._atomic_increment(path)
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == 0o600, f"expected 0o600 after rewrite, got {oct(mode)}"


class TestIsReadTool:
    """Feature: Classify tools as discovery reads.

    As the hook
    I want to know which tools increment the read counter
    So that only Read/Grep/Glob and discovery Bash commands contribute.

    Bash is a candidate because Glob and Grep are absent by default on
    macOS, Linux and WSL. Whether one command counts is decided by
    _bash_read_weight, tested in TestShellSearchesCountAgainstTheBudget.
    """

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "tool_name,expected",
        [
            ("Read", True),
            ("Grep", True),
            ("Glob", True),
            ("Write", False),
            ("Edit", False),
            ("MultiEdit", False),
            ("Bash", True),
            ("Monitor", False),
        ],
        ids=["Read", "Grep", "Glob", "Write", "Edit", "MultiEdit", "Bash", "Monitor"],
    )
    def test_read_tool_classification(self, hook_module, tool_name, expected):
        """
        Scenario: Correctly classify read vs non-read tools
        Given a tool name
        When _is_read_tool is called
        Then it returns True only for Read/Grep/Glob
        """
        assert hook_module._is_read_tool(tool_name) == expected


class TestMainHook:
    """Feature: Hook main() tracks reads and warns over budget.

    As the Claude Code hook runner
    I want the hook to warn when read budget is exceeded
    So that the bounded-discovery vow is surfaced to the developer.
    """

    @pytest.mark.unit
    def test_read_below_budget_passes_silently(self, hook_module, capsys, tmp_path):
        """
        Scenario: Read calls below budget pass without warning
        Given a fresh session with 5 reads counted
        When main() is called with a Read tool
        Then no warning JSON is emitted
        """
        counter_path = tmp_path / "vow_read_counter_test-session.json"
        _seed_counter(counter_path, 5)

        stdin_data = _make_input(tool_name="Read", session_id="test-session")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit) as exc:
                    hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == ""

    @pytest.mark.unit
    def test_warn_when_budget_exceeded(self, hook_module, capsys, tmp_path):
        """
        Scenario: Warning emitted when read count exceeds 15
        Given a session with 15 reads already counted
        When main() is called with a Read tool
        Then stdout JSON nests additionalContext under hookSpecificOutput
        (issue #580: Claude Code 2.1.178 rejects a top-level
        additionalContext key with "(root): Invalid input"; the valid
        PreToolUse shape nests it under hookSpecificOutput with
        hookEventName, matching the sibling tdd_bdd_gate hook)
        """
        counter_path = tmp_path / "vow_read_counter_test-session2.json"
        _seed_counter(counter_path, 15)

        stdin_data = _make_input(tool_name="Read", session_id="test-session2")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit) as exc:
                    hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        # Schema check: no invalid top-level additionalContext key.
        assert "additionalContext" not in output
        hso = output["hookSpecificOutput"]
        assert hso["hookEventName"] == "PreToolUse"
        ctx = hso["additionalContext"]
        assert "Bounded discovery" in ctx
        assert "15" in ctx or "16" in ctx

    @pytest.mark.unit
    def test_non_tracked_tool_exits_silently(self, hook_module, capsys, tmp_path):
        """
        Scenario: Untracked tool types pass through without counter change
        Given a Bash tool call
        When main() runs
        Then no output and counter unchanged
        """
        counter_path = tmp_path / "vow_read_counter_test-session4.json"
        _seed_counter(counter_path, 3)

        stdin_data = json.dumps(
            {
                "tool_name": "Bash",
                "session_id": "test-session4",
                "tool_input": {"command": "git status"},
            }
        )
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit) as exc:
                    hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == ""
        # Counter should NOT be incremented for Bash
        assert _counter_value(counter_path) == 3

    @pytest.mark.unit
    def test_malformed_stdin_exits_cleanly(self, hook_module, capsys):
        """
        Scenario: Malformed stdin does not crash the hook
        Given non-JSON input on stdin
        When main() runs
        Then it exits 0 without output (fail-safe)
        """
        with patch("sys.stdin", StringIO("not valid json")):
            with pytest.raises(SystemExit) as exc:
                hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == ""

    @pytest.mark.unit
    def test_session_id_from_stdin_json(self, hook_module, capsys, tmp_path):
        """
        Scenario: Session ID is read from stdin JSON field
        Given a stdin payload with session_id=abc123
        When main() runs
        Then the counter file is named for abc123
        """
        observed_paths = []

        original_counter_path = hook_module._counter_path

        def tracking_counter_path(session_id):
            path = original_counter_path(session_id)
            observed_paths.append((session_id, path))
            # Redirect to tmp_path so we don't write to /tmp during tests
            return tmp_path / path.name

        stdin_data = json.dumps(
            {
                "tool_name": "Read",
                "session_id": "abc123",
                "tool_input": {"file_path": "/x.py"},
            }
        )
        with patch.object(
            hook_module, "_counter_path", side_effect=tracking_counter_path
        ):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()

        assert any("abc123" in str(p) for _, p in observed_paths)


class TestGetSessionId:
    """Feature: Session ID resolution from stdin, env var, or fallback.

    As the hook
    I want to resolve the session ID from multiple sources
    So that counter files are scoped to the correct session.
    """

    @pytest.mark.unit
    def test_session_id_from_stdin_data(self, hook_module):
        """
        Scenario: Session ID taken from stdin JSON when present
        Given a data dict with session_id='sid-001'
        When _get_session_id is called
        Then it returns 'sid-001'
        """
        assert hook_module._get_session_id({"session_id": "sid-001"}) == "sid-001"

    @pytest.mark.unit
    def test_session_id_falls_back_to_env_var(self, hook_module):
        """
        Scenario: Session ID taken from CLAUDE_SESSION_ID env var when stdin missing
        Given an empty data dict
        And CLAUDE_SESSION_ID=env-session-xyz in the environment
        When _get_session_id is called
        Then it returns 'env-session-xyz'
        """
        with patch.dict("os.environ", {"CLAUDE_SESSION_ID": "env-session-xyz"}):
            assert hook_module._get_session_id({}) == "env-session-xyz"

    @pytest.mark.unit
    def test_cursor_conversation_id_is_the_session(self, hook_module):
        """
        Scenario: Cursor hook input carries conversation_id, no session_id
        Given a Cursor payload and CLAUDE_SESSION_ID set elsewhere
        When _get_session_id is called
        Then it returns the conversation_id, not the env or pid fallback
        """
        with patch.dict("os.environ", {"CLAUDE_SESSION_ID": "env-session-xyz"}):
            sid = hook_module._get_session_id({"conversation_id": "conv-42"})
        assert sid == "conv-42"

    @pytest.mark.unit
    def test_session_id_wins_over_conversation_id(self, hook_module):
        """
        Scenario: A payload carries both ids
        When _get_session_id is called
        Then session_id is used, so Claude Code counters keep their names
        """
        data = {"session_id": "sid-001", "conversation_id": "conv-42"}
        assert hook_module._get_session_id(data) == "sid-001"

    @pytest.mark.unit
    def test_session_id_falls_back_to_process_scope(self, hook_module):
        """
        Scenario: Session ID falls back to a per-process token, not a shared
        constant, when no real source is available
        Given an empty data dict
        And CLAUDE_SESSION_ID is not set in the environment
        When _get_session_id is called
        Then it returns a process-scoped id containing the parent pid
        (issue #580: a fixed 'default' filename made every session share
        one counter, so a stale count>15 bled into every later session.
        Scoping to os.getppid() gives each Claude Code process its own
        counter)
        """
        env = {k: v for k, v in _os.environ.items() if k != "CLAUDE_SESSION_ID"}
        with patch.dict("os.environ", env, clear=True):
            sid = hook_module._get_session_id({})
        assert sid != "default"
        assert str(_os.getppid()) in sid

    @pytest.mark.unit
    def test_stdin_session_id_takes_priority_over_env(self, hook_module):
        """
        Scenario: Stdin session_id wins over env var when both present
        Given a data dict with session_id='from-stdin'
        And CLAUDE_SESSION_ID=from-env in the environment
        When _get_session_id is called
        Then it returns 'from-stdin'
        """
        with patch.dict("os.environ", {"CLAUDE_SESSION_ID": "from-env"}):
            assert (
                hook_module._get_session_id({"session_id": "from-stdin"})
                == "from-stdin"
            )


class TestShadowMode:
    """Feature: Shadow mode controls warn vs. block when budget exceeded.

    As the Night Market Flow vow enforcement system
    I want bounded-reads to warn by default and block when configured
    So that the vow can graduate from advisory to Hard enforcement
    without a disruptive cutover.
    """

    @pytest.mark.unit
    def test_shadow_mode_on_by_default(self, hook_module):
        """
        Scenario: Shadow mode is active when VOW_SHADOW_MODE is unset
        Given VOW_SHADOW_MODE is not in the environment
        When shadow_mode_active() is called
        Then it returns True (warn-only)
        """
        env = {
            k: v for k, v in __import__("os").environ.items() if k != "VOW_SHADOW_MODE"
        }
        with patch.dict("os.environ", env, clear=True):
            assert hook_module.shadow_mode_active() is True

    @pytest.mark.unit
    @pytest.mark.parametrize("value", ["1", "true", "yes", "TRUE"])
    def test_shadow_mode_on_for_truthy_values(self, hook_module, value):
        """
        Scenario: Shadow mode stays on for truthy env var values
        Given VOW_SHADOW_MODE=<truthy>
        When shadow_mode_active() is called
        Then it returns True
        """
        with patch.dict("os.environ", {"VOW_SHADOW_MODE": value}):
            assert hook_module.shadow_mode_active() is True

    @pytest.mark.unit
    @pytest.mark.parametrize("value", ["0", "false", "no", " 0"])
    def test_shadow_mode_off_for_falsy_values(self, hook_module, value):
        """
        Scenario: Shadow mode turns off for falsy env var values
        Given VOW_SHADOW_MODE=<falsy>
        When shadow_mode_active() is called
        Then it returns False (blocking enabled)
        """
        with patch.dict("os.environ", {"VOW_SHADOW_MODE": value}):
            assert hook_module.shadow_mode_active() is False

    @pytest.mark.unit
    def test_warn_decision_in_shadow_mode(self, hook_module, capsys, tmp_path):
        """
        Scenario: Budget exceeded in shadow mode emits additionalContext
        Given VOW_SHADOW_MODE=1 (default)
        And a session with 15 reads already counted
        When main() fires a Read call
        Then the output JSON nests additionalContext (mentioning shadow
        mode) under hookSpecificOutput
        (issue #580: shadow-mode advisory nests additionalContext under
        hookSpecificOutput. Claude Code 2.1.178 rejects a top-level
        additionalContext key)
        """
        counter_path = tmp_path / "vow_read_counter_shadow-warn.json"
        _seed_counter(counter_path, 15)
        stdin_data = _make_input(tool_name="Read", session_id="shadow-warn")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.dict("os.environ", {"VOW_SHADOW_MODE": "1"}):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        assert "additionalContext" not in output
        hso = output["hookSpecificOutput"]
        assert hso["hookEventName"] == "PreToolUse"
        ctx = hso["additionalContext"]
        assert "Shadow mode" in ctx
        assert "[vow-bounded-reads] WARN" in captured.err

    @pytest.mark.unit
    def test_block_decision_when_shadow_mode_off(self, hook_module, capsys, tmp_path):
        """
        Scenario: Budget exceeded with VOW_SHADOW_MODE=0 emits block decision
        Given VOW_SHADOW_MODE=0
        And a session with 15 reads already counted
        When main() fires a Read call
        Then the output JSON nests permissionDecision=deny with a reason
        (issue #580: block-mode nests permissionDecision/
        permissionDecisionReason under hookSpecificOutput, matching the
        sibling vow_no_emoji_commits / guard_scope_ramp hooks. Claude
        Code 2.1.178 rejects top-level decision/reason keys)
        """
        counter_path = tmp_path / "vow_read_counter_shadow-block.json"
        _seed_counter(counter_path, 15)
        stdin_data = _make_input(tool_name="Read", session_id="shadow-block")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.dict("os.environ", {"VOW_SHADOW_MODE": "0"}):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        output = json.loads(captured.out)
        assert "decision" not in output
        hso = output["hookSpecificOutput"]
        assert hso["hookEventName"] == "PreToolUse"
        assert hso["permissionDecision"] == "deny"
        assert "Bounded discovery" in hso["permissionDecisionReason"]
        assert "[vow-bounded-reads] BLOCK" in captured.err


class TestBudgetBoundary:
    """Feature: Budget boundary is checked with strict greater-than.

    As the hook
    I want reads at exactly the budget to pass silently
    So that count=15 is the last allowed read, not the first blocked one.
    """

    @pytest.mark.unit
    def test_read_at_exact_budget_does_not_warn(self, hook_module, capsys, tmp_path):
        """
        Scenario: Read at exactly budget (count goes 14 to 15) passes silently
        Given a session with 14 reads already counted
        When main() fires a Read tool
        Then no warning is emitted (budget is 15, check is > not >=)
        """
        counter_path = tmp_path / "vow_read_counter_boundary.json"
        _seed_counter(counter_path, 14)
        stdin_data = _make_input(tool_name="Read", session_id="boundary")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.dict("os.environ", {"VOW_SHADOW_MODE": "0"}):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == ""
        assert _counter_value(counter_path) == 15

    @pytest.mark.unit
    def test_write_failure_exits_cleanly(self, hook_module, capsys, tmp_path):
        """
        Scenario: Counter write failure exits 0 without crashing the hook
        Given the counter open raises PermissionError (sandbox deny or /tmp full)
        When main() fires a Read tool call
        Then exit code is 0 and stdout is empty (hook must not crash the agent)
        And the increment's own handler reports it, not main()'s catch-all

        ``hook_module.os`` is the global ``os``, so patching its ``open``
        fails every open on the path and main()'s catch-all hides a broken
        counter handler (issues #496, #1304). The patch is on the hook's
        own ``secure_open`` instead.
        """
        counter_path = tmp_path / "vow_read_counter_perm-error.json"
        stdin_data = _make_input(tool_name="Read", session_id="perm-error")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.object(
                hook_module, "secure_open", side_effect=PermissionError("no space")
            ) as counter_open:
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        counter_open.assert_called_once()
        assert counter_open.call_args.args[0] == counter_path
        captured = capsys.readouterr()
        assert captured.out.strip() == ""
        assert "counter increment failed: no space" in captured.err
        assert not counter_path.exists()


class TestIntegration:
    """Integration: read-reset-read cycle correctly restarts the counter.

    As the Night Market Flow vow enforcement system
    I want reads after a reset to start at 1
    So that counter path divergence between the two scripts is caught early.
    """

    @pytest.fixture
    def reset_module(self):
        """Import vow_bounded_reads_reset via importlib."""
        hooks_path = Path(__file__).resolve().parents[3] / "hooks"
        module_path = hooks_path / "vow_bounded_reads_reset.py"
        spec = importlib.util.spec_from_file_location(
            "vow_bounded_reads_reset", module_path
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["vow_bounded_reads_reset"] = mod
        spec.loader.exec_module(mod)
        return mod

    @pytest.mark.unit
    def test_read_reset_read_cycle_restarts_cleanly(
        self, hook_module, reset_module, capsys, tmp_path
    ):
        """
        Scenario: Counter restarts from 1 after a reset
        Given both scripts use the same counter path formula
        When 15 reads are counted, then a reset fires, then a new read fires
        Then the count is 1 and no warning is emitted
        """
        session_id = "integration-cycle"
        counter_path = tmp_path / hook_module._counter_path(session_id).name

        # Phase 1: pre-load counter to budget
        _seed_counter(counter_path, 15)
        assert _counter_value(counter_path) == 15

        # Phase 2: reset fires on a Write call
        stdin_reset = json.dumps({"tool_name": "Write", "session_id": session_id})
        with patch.object(reset_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_reset)):
                with pytest.raises(SystemExit):
                    reset_module.main()
        assert _counter_value(counter_path) == 0

        # Phase 3: next Read starts fresh at 1: no warning even with blocking on
        stdin_read = _make_input(tool_name="Read", session_id=session_id)
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.dict("os.environ", {"VOW_SHADOW_MODE": "0"}):
                with patch("sys.stdin", StringIO(stdin_read)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        captured = capsys.readouterr()
        assert captured.out.strip() == ""
        assert _counter_value(counter_path) == 1


class TestCounterLifetime:
    """Feature: Stale counters do not bleed across sessions (issue #580).

    As the Night Market Flow vow enforcement system
    I want a counter left over from a prior session to be ignored
    So that a stale count>budget cannot make every future Read in an
    unrelated later session emit advisory output.
    """

    @pytest.mark.unit
    def test_stale_counter_is_reset_on_increment(self, hook_module, tmp_path):
        """
        Scenario: A counter older than the TTL is treated as a fresh start
        Given a counter file holding count=20 whose mtime is far in the past
        When _atomic_increment is called
        Then it returns 1 (the stale value is discarded), not 21
        """
        path = tmp_path / "vow_read_counter_stale.json"
        _seed_counter(path, 20)
        # Age the file well past the TTL.
        old = _time.time() - hook_module._COUNTER_TTL_SECONDS - 60
        _os.utime(path, (old, old))

        assert hook_module._atomic_increment(path) == 1
        assert _counter_value(path) == 1

    @pytest.mark.unit
    def test_fresh_counter_is_not_reset(self, hook_module, tmp_path):
        """
        Scenario: A recently-written counter keeps its value
        Given a counter file holding count=5 written just now
        When _atomic_increment is called
        Then it returns 6 (no spurious reset within the TTL)
        """
        path = tmp_path / "vow_read_counter_fresh.json"
        _seed_counter(path, 5)
        assert hook_module._atomic_increment(path) == 6

    @pytest.mark.unit
    def test_missing_session_stale_counter_emits_no_advisory(
        self, hook_module, capsys, tmp_path
    ):
        """
        Scenario: A stale shared counter does not trigger advisory output for
        a fresh session that has no session_id
        Given no session_id and a stale counter at the process-scoped path
              holding count=99
        When main() fires a single Read
        Then the stale value is discarded and no advisory is emitted
        """
        counter_path = tmp_path / "vow_read_counter_pid-stale.json"
        _seed_counter(counter_path, 99)
        old = _time.time() - hook_module._COUNTER_TTL_SECONDS - 60
        _os.utime(counter_path, (old, old))

        stdin_data = json.dumps(
            {"tool_name": "Read", "tool_input": {"file_path": "/x.py"}}
        )
        env = {k: v for k, v in _os.environ.items() if k != "CLAUDE_SESSION_ID"}
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.dict("os.environ", env, clear=True):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        assert capsys.readouterr().out.strip() == ""
        assert _counter_value(counter_path) == 1


class TestAtomicIncrement:
    """Feature: Counter increments are parallel-safe (issue #418).

    As the Night Market Flow vow enforcement system
    I want concurrent Read tool calls to never lose increments
    So that the budget reflects the true number of discovery reads
    even when Claude Code dispatches reads in parallel (2.1.72+).
    """

    @pytest.mark.unit
    def test_atomic_increment_returns_sequential_values(self, hook_module, tmp_path):
        """
        Scenario: Sequential calls return strictly increasing counts
        Given a fresh counter
        When _atomic_increment is called three times in serial
        Then it returns 1, 2, 3 and the persisted count is 3
        """
        path = tmp_path / "vow_read_counter_seq.json"
        assert hook_module._atomic_increment(path) == 1
        assert hook_module._atomic_increment(path) == 2
        assert hook_module._atomic_increment(path) == 3
        assert _counter_value(path) == 3

    @pytest.mark.unit
    def test_atomic_increment_initial_call_creates_file(self, hook_module, tmp_path):
        """
        Scenario: Counter file is created on first increment
        Given no counter file exists
        When _atomic_increment is called
        Then the file is created with 0o600 perms and count=1
        """
        path = tmp_path / "vow_read_counter_create.json"
        assert not path.exists()
        result = hook_module._atomic_increment(path)
        assert result == 1
        assert path.exists()
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == 0o600, f"expected 0o600, got {oct(mode)}"

    @pytest.mark.unit
    def test_atomic_increment_no_lost_updates_under_concurrency(
        self, hook_module, tmp_path
    ):
        """
        Scenario: Concurrent increments from many threads sum correctly
        Given 50 threads each calling _atomic_increment once
        When all threads complete
        Then the persisted count equals 50 (no lost updates)

        Note: this smoke test alone cannot prove flock is doing any
        work, because CPython's GIL serializes the RMW faster than
        threads can race. The deterministic-race tests below
        (`..._prevents_lost_updates_under_injected_race` and the
        paired `..._loses_updates_without_flock_under_injected_race`)
        are what actually gate the flock fix.
        """
        path = tmp_path / "vow_read_counter_parallel.json"
        n_threads = 50
        results: list[int] = []
        results_lock = threading.Lock()
        barrier = threading.Barrier(n_threads)

        def worker():
            barrier.wait()  # release all threads at once to maximize contention
            value = hook_module._atomic_increment(path)
            with results_lock:
                results.append(value)

        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Final persisted count must equal the number of increments.
        assert _counter_value(path) == n_threads, (
            f"lost updates: expected {n_threads} increments, got {_counter_value(path)}"
        )
        # Returned values must form the set 1..n_threads (no duplicates,
        # no skipped values).
        assert sorted(results) == list(range(1, n_threads + 1))

    @pytest.mark.unit
    def test_atomic_increment_prevents_lost_updates_under_injected_race(
        self, hook_module, tmp_path, monkeypatch
    ):
        """
        Scenario: With flock, injected sleep inside the RMW does not lose updates
        Given `os.read` is patched to sleep 5ms after reading
          And 20 threads are released simultaneously to increment
          And `_HAS_FCNTL=True` (flock active)
        When all threads complete
        Then the persisted count equals 20 and every return value is unique

        The injected sleep is what makes this test meaningful. Without
        injection, the GIL serializes the RMW in under a millisecond
        and the unflocked path also passes. With
        the 5ms sleep between `os.read` and `os.write`, the race
        window is large enough that lost updates WOULD occur if flock
        were absent, which the paired negative-control test below
        demonstrates.
        """
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("requires fcntl (POSIX-only)")

        path = tmp_path / "vow_read_counter_flocked_race.json"
        n_threads = 20
        real_read = _os.read

        def slow_read(fd, size):
            data = real_read(fd, size)
            time.sleep(0.005)  # widen RMW window past GIL serialization
            return data

        monkeypatch.setattr(hook_module.os, "read", slow_read)

        results: list[int] = []
        results_lock = threading.Lock()
        barrier = threading.Barrier(n_threads)

        def worker():
            barrier.wait()
            value = hook_module._atomic_increment(path)
            with results_lock:
                results.append(value)

        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert _counter_value(path) == n_threads, (
            f"flock failed to prevent lost updates under injected race: "
            f"final={_counter_value(path)} expected={n_threads}"
        )
        assert sorted(results) == list(range(1, n_threads + 1)), (
            f"duplicate or skipped return values: {sorted(results)}"
        )

    @pytest.mark.unit
    def test_atomic_increment_loses_updates_without_flock_under_injected_race(
        self, hook_module, tmp_path, monkeypatch
    ):
        """
        Scenario: Without flock, injected sleep produces lost updates (negative control)
        Given `os.read` is patched to sleep 5ms after reading
          And 20 threads are released simultaneously to increment
          And `_HAS_FCNTL=False` (flock disabled)
        When all threads complete
        Then the persisted count is strictly less than 20

        This is the paired negative control for the positive test
        above: it proves the injected race is real and the positive
        test is actually exercising flock. If this test ever passes
        with `final == n_threads`, the race injection has become
        ineffective and both tests must be revisited.
        """
        path = tmp_path / "vow_read_counter_unflocked_race.json"
        monkeypatch.setattr(_vow_utils(hook_module), "_HAS_FCNTL", False)

        n_threads = 20
        real_read = _os.read

        def slow_read(fd, size):
            data = real_read(fd, size)
            time.sleep(0.005)
            return data

        monkeypatch.setattr(hook_module.os, "read", slow_read)

        barrier = threading.Barrier(n_threads)

        def worker():
            barrier.wait()
            hook_module._atomic_increment(path)

        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        final = _counter_value(path)
        assert final < n_threads, (
            f"negative control failed: final={final} equals n_threads={n_threads} "
            "-- injected race is not effective, so the paired positive test "
            "cannot distinguish flock from no-flock"
        )

    @pytest.mark.unit
    def test_atomic_increment_50_thread_unfenced_documents_race(
        self, hook_module, tmp_path, monkeypatch
    ):
        """
        Scenario: Document the 50-thread Windows-fallback behavior
        Given _HAS_FCNTL=False (Windows / free-threaded interpreters)
          And os.read is patched to sleep 5ms inside the RMW window
          And 50 threads are released simultaneously
        When all threads complete
        Then lost updates manifest as len(set(results)) < 50

        This documents that the unfenced path on Windows is *susceptible*
        to lost updates when the GIL no longer serializes the RMW.
        Operators relying on flock for correctness need to know the
        Windows path degrades silently.
        """
        monkeypatch.setattr(_vow_utils(hook_module), "_HAS_FCNTL", False)
        path = tmp_path / "vow_read_counter_nofcntl_50_thread.json"
        n_threads = 50
        real_read = _os.read

        def slow_read(fd, size):
            data = real_read(fd, size)
            time.sleep(0.005)
            return data

        monkeypatch.setattr(hook_module.os, "read", slow_read)

        results: list[int] = []
        results_lock = threading.Lock()
        barrier = threading.Barrier(n_threads)

        def worker():
            barrier.wait()
            value = hook_module._atomic_increment(path)
            with results_lock:
                results.append(value)

        threads = [threading.Thread(target=worker) for _ in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Without flock and with the injected race, lost updates are
        # expected: distinct return values are strictly fewer than the
        # number of threads. If this ever stops holding, the race is no
        # longer effective and the paired flocked test should be
        # revisited.
        assert len(set(results)) < n_threads, (
            f"unfenced 50-thread test produced {len(set(results))} "
            f"distinct values for {n_threads} threads -- race injection "
            "may have become ineffective"
        )

    @pytest.mark.unit
    def test_atomic_increment_succeeds_when_fchmod_raises(
        self, hook_module, tmp_path, monkeypatch
    ):
        """
        Scenario: fchmod failure does not break increment
        Given the underlying filesystem rejects fchmod (e.g. some FUSE
              mounts, network filesystems)
        When _atomic_increment runs
        Then the swallowed OSError does not corrupt state
        And the counter still advances correctly
        """

        def raising_fchmod(_fd, _mode):
            raise OSError("permission rejected by filesystem")

        monkeypatch.setattr(hook_module.os, "fchmod", raising_fchmod)
        path = tmp_path / "vow_read_counter_fchmod_fail.json"
        assert hook_module._atomic_increment(path) == 1
        assert hook_module._atomic_increment(path) == 2
        # File contents must remain a valid JSON object with the
        # expected count, despite fchmod failures.
        parsed = json.loads(path.read_bytes())
        assert parsed == {"count": 2}

    @pytest.mark.unit
    def test_atomic_increment_falls_back_when_fcntl_missing(
        self, hook_module, tmp_path, monkeypatch
    ):
        """
        Scenario: Atomic increment still works when fcntl is unavailable
        Given the runtime has no working fcntl module (e.g. Windows)
        When _atomic_increment is called
        Then it still increments correctly, just without OS-level locking
        """
        path = tmp_path / "vow_read_counter_nofcntl.json"
        monkeypatch.setattr(_vow_utils(hook_module), "_HAS_FCNTL", False)
        assert hook_module._atomic_increment(path) == 1
        assert hook_module._atomic_increment(path) == 2
        assert _counter_value(path) == 2

    @pytest.mark.unit
    def test_flock_failure_emits_stderr_warning(
        self, hook_module, tmp_path, capsys, monkeypatch
    ):
        """
        Scenario: flock unavailability surfaces as a stderr warning
        Given fcntl.flock raises OSError (e.g. NFS, exhausted fd table)
        When _atomic_increment runs
        Then the increment still completes
        And a "[vow-bounded-reads] WARN: flock unavailable" line is on stderr
        """
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("fcntl unavailable; skipping fcntl warning test")

        def raising_flock(_fd, _op):
            raise OSError(errno.EWOULDBLOCK, "lock contention")

        monkeypatch.setattr(_vow_utils(hook_module)._fcntl, "flock", raising_flock)
        path = tmp_path / "vow_read_counter_flock_warn.json"
        result = hook_module._atomic_increment(path)
        assert result == 1
        captured = capsys.readouterr()
        assert "flock unavailable" in captured.err
        assert "[vow-bounded-reads] WARN" in captured.err

    @pytest.mark.unit
    def test_flock_runtimeerror_also_emits_stderr_warning(
        self, hook_module, tmp_path, capsys, monkeypatch
    ):
        """
        Scenario: flock raises a non-OSError condition (FUSE/Windows shim)
        Given _fcntl.flock raises RuntimeError on a platform that
        loaded fcntl but does not actually support flock at runtime
        When _atomic_increment runs
        Then the increment still completes
        And the "flock unavailable" warning still fires.

        Regression: a narrow ``except OSError`` would propagate the
        RuntimeError to the outer ``except Exception`` and surface
        only as the generic "counter increment failed" line, losing
        the specific flock-unavailability signal.
        """
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("fcntl unavailable; skipping non-OSError flock test")

        def raising_flock(_fd, _op):
            raise RuntimeError("simulated FUSE-layer flock not implemented")

        monkeypatch.setattr(_vow_utils(hook_module)._fcntl, "flock", raising_flock)
        path = tmp_path / "vow_read_counter_flock_rt.json"
        result = hook_module._atomic_increment(path)
        assert result == 1
        captured = capsys.readouterr()
        assert "flock unavailable" in captured.err, (
            f"non-OSError flock failures must surface the same warning; "
            f"got: {captured.err!r}"
        )

    @pytest.mark.unit
    def test_unlock_failure_emits_stderr_warning(
        self, hook_module, tmp_path, capsys, monkeypatch
    ):
        """
        Scenario: flock(LOCK_UN) fails after a successful LOCK_EX
        Given an environment where unlock raises OSError
              (lock leak risk, e.g. fd already closed by signal handler)
        When _atomic_increment runs to completion
        Then a "[vow-bounded-reads] WARN: flock unlock failed" line is on stderr
        And the increment still returns the new count.

        Asymmetry between acquire-side and release-side observability
        was previously a silent failure mode: a leaked lock on
        shutdown showed nothing in the operator log. This test pins
        the symmetric pattern.
        """
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("fcntl unavailable; skipping unlock warning test")

        original_flock = _vow_utils(hook_module)._fcntl.flock
        unlock_op = _vow_utils(hook_module)._fcntl.LOCK_UN

        def selective_flock(fd, op):
            if op == unlock_op:
                raise OSError(9, "Bad file descriptor (simulated)")
            return original_flock(fd, op)

        monkeypatch.setattr(_vow_utils(hook_module)._fcntl, "flock", selective_flock)
        path = tmp_path / "vow_read_counter_unlock_warn.json"
        result = hook_module._atomic_increment(path)
        assert result == 1
        captured = capsys.readouterr()
        assert "flock unlock failed" in captured.err, (
            f"unlock failures must be surfaced for symmetry with the "
            f"acquire-side warning; got: {captured.err!r}"
        )

    @pytest.mark.unit
    def test_atomic_increment_survives_corrupt_file(self, hook_module, tmp_path):
        """
        Scenario: Corrupt counter file is treated as zero, then incremented to 1
        Given a counter file containing garbage
        When _atomic_increment is called
        Then it returns 1 (resets state safely) without raising
        """
        path = tmp_path / "vow_read_counter_corrupt.json"
        path.write_text("not valid json at all")
        assert hook_module._atomic_increment(path) == 1
        assert _counter_value(path) == 1

    @pytest.mark.unit
    def test_main_uses_atomic_increment(self, hook_module, capsys, tmp_path):
        """
        Scenario: Hook main() drives the counter via _atomic_increment
        Given a fresh counter and a Read tool call
        When main() runs
        Then the counter advances from 0 to 1 atomically (no separate
        read/write call sequence on the file)

        This guards against regression where main() reverts to the
        non-atomic read-then-write pair the hook no longer carries.
        """
        counter_path = tmp_path / "vow_read_counter_main-atomic.json"
        call_count = {"n": 0}
        original = hook_module._atomic_increment

        def tracking(path, weight=1.0, settle=None):
            call_count["n"] += 1
            return original(path, weight, settle)

        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.object(hook_module, "_atomic_increment", side_effect=tracking):
                with patch("sys.stdin", StringIO(_make_input())):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()
        assert exc.value.code == 0
        assert call_count["n"] == 1, "main() must call _atomic_increment exactly once"
        assert _counter_value(counter_path) == 1


class TestAtomicReset:
    """Feature: Counter reset is parallel-safe.

    As the Night Market Flow vow enforcement system
    I want the reset hook to coordinate with concurrent reads
    So that a Read in flight cannot clobber a Write-triggered reset.
    """

    @pytest.fixture
    def reset_module(self):
        """Import vow_bounded_reads_reset via importlib."""
        hooks_path = Path(__file__).resolve().parents[3] / "hooks"
        module_path = hooks_path / "vow_bounded_reads_reset.py"
        spec = importlib.util.spec_from_file_location(
            "vow_bounded_reads_reset", module_path
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["vow_bounded_reads_reset"] = mod
        spec.loader.exec_module(mod)
        return mod

    @pytest.mark.unit
    def test_atomic_reset_zeros_counter(self, reset_module, hook_module, tmp_path):
        """
        Scenario: _atomic_reset truncates the counter to zero
        Given a counter file with count=42
        When _atomic_reset is called
        Then the persisted count is 0 and perms are 0o600
        """
        path = tmp_path / "vow_read_counter_reset.json"
        _seed_counter(path, 42)
        reset_module._atomic_reset(path)
        assert _counter_value(path) == 0
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode == 0o600, f"expected 0o600, got {oct(mode)}"

    @pytest.mark.unit
    def test_atomic_reset_concurrent_with_increment(
        self, reset_module, hook_module, tmp_path
    ):
        """
        Scenario: Reset interleaved with increments produces consistent state
        Given a counter being incremented concurrently
        When a reset fires mid-stream
        Then the final state is either a low count (post-reset increments
        only) or matches the number of increments that completed before
        the reset, but the file is never corrupt and never negative.
        """
        path = tmp_path / "vow_read_counter_reset-race.json"
        n_increments = 30
        barrier = threading.Barrier(n_increments + 1)

        def incrementer():
            barrier.wait()
            hook_module._atomic_increment(path)

        def resetter():
            barrier.wait()
            reset_module._atomic_reset(path)

        threads = [threading.Thread(target=incrementer) for _ in range(n_increments)]
        threads.append(threading.Thread(target=resetter))
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Strict integrity check: the raw bytes on disk
        # must parse as a single valid JSON object with a non-negative
        # integer `count` field. Going through the lenient `_counter_value` helper alone
        # is not sufficient because that helper returns 0 on parse
        # errors, which would make any corruption silently satisfy a
        # range assertion.
        raw_bytes = path.read_bytes()
        assert raw_bytes, "counter file is empty after reset+increment race"
        try:
            parsed = json.loads(raw_bytes)
        except json.JSONDecodeError as exc:
            pytest.fail(
                f"counter file is corrupt after reset+increment race: "
                f"{exc}; raw bytes = {raw_bytes!r}"
            )
        assert isinstance(parsed, dict), (
            f"counter file parsed to non-dict {type(parsed).__name__}: {parsed!r}"
        )
        assert "count" in parsed, f"counter file missing 'count' key: {parsed!r}"
        count_value = parsed["count"]
        # A short Read costs 0.5 (bounded-discovery.md), so the count is a
        # JSON number; a bool or string would still mean a corrupt write.
        assert isinstance(count_value, (int, float)) and not isinstance(
            count_value, bool
        ), f"'count' is {type(count_value).__name__}, not a number: {count_value!r}"
        assert 0 <= count_value <= n_increments, (
            f"count {count_value} outside [0, {n_increments}] -- "
            "indicates lost write or interleaved update"
        )


# ---------------------------------------------------------------------------
# IMB-017: extract _read_state and _write_with_fd helpers
# ---------------------------------------------------------------------------


class TestReadWithLock:
    """_read_state(fd) returns the current count first, from an open fd.

    GIVEN an open file descriptor
    WHEN _read_state is called
    THEN it returns the integer count from the JSON content, or 0 on
         empty / invalid / TTL-expired content.
    """

    def test_returns_count_from_valid_json(self, tmp_path: Path, hook_module) -> None:
        counter_file = tmp_path / "counter.json"
        counter_file.write_bytes(b'{"count": 7}')
        fd = os.open(str(counter_file), os.O_RDWR)
        try:
            result = hook_module._read_state(fd)[0]
        finally:
            os.close(fd)
        assert result == 7

    def test_returns_zero_for_empty_file(self, tmp_path: Path, hook_module) -> None:
        counter_file = tmp_path / "counter.json"
        counter_file.write_bytes(b"")
        fd = os.open(str(counter_file), os.O_RDWR)
        try:
            result = hook_module._read_state(fd)[0]
        finally:
            os.close(fd)
        assert result == 0

    def test_returns_zero_for_invalid_json(self, tmp_path: Path, hook_module) -> None:
        counter_file = tmp_path / "counter.json"
        counter_file.write_bytes(b"not-json")
        fd = os.open(str(counter_file), os.O_RDWR)
        try:
            result = hook_module._read_state(fd)[0]
        finally:
            os.close(fd)
        assert result == 0


class TestWriteWithFd:
    """_write_with_fd(fd, count) writes the count as JSON to an open fd.

    GIVEN an open file descriptor
    WHEN _write_with_fd is called with a count
    THEN the fd contains JSON with the count and prior content is replaced.
    """

    def test_writes_count_as_json(self, tmp_path: Path, hook_module) -> None:
        counter_file = tmp_path / "counter.json"
        counter_file.write_bytes(b"")
        fd = os.open(str(counter_file), os.O_RDWR)
        try:
            hook_module._write_with_fd(fd, 5)
            os.lseek(fd, 0, os.SEEK_SET)
            raw = os.read(fd, 4096)
        finally:
            os.close(fd)
        parsed = json.loads(raw)
        assert parsed == {"count": 5}

    def test_overwrites_existing_content(self, tmp_path: Path, hook_module) -> None:
        counter_file = tmp_path / "counter.json"
        counter_file.write_bytes(b'{"count": 99, "extra": true}')
        fd = os.open(str(counter_file), os.O_RDWR)
        try:
            hook_module._write_with_fd(fd, 1)
            os.lseek(fd, 0, os.SEEK_SET)
            raw = os.read(fd, 4096)
        finally:
            os.close(fd)
        parsed = json.loads(raw)
        assert parsed == {"count": 1}


class TestReadsAreWeightedPerTheBoundedDiscoveryRule:
    """Feature: count reads the way .claude/rules/bounded-discovery.md does.

    The rule: a Read is 1, a content Grep is 1, a files_with_matches Grep
    and a Glob are free, and a Read limited to under 50 lines is 0.5.
    Every Read/Grep/Glob added exactly 1, so
    10 Globs, 10 path Greps and 1 Read cost 21 instead of 1.
    """

    def _run(self, hook_module, counter_path, tool_name, tool_input):
        stdin_data = json.dumps(
            {
                "tool_name": tool_name,
                "session_id": "weights",
                "tool_input": tool_input,
            }
        )
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        return json.loads(counter_path.read_text(encoding="utf-8"))["count"]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("tool_name", "tool_input", "cost"),
        [
            ("Glob", {"pattern": "**/*.py"}, 0),
            ("Grep", {"pattern": "x"}, 0),
            ("Grep", {"pattern": "x", "output_mode": "files_with_matches"}, 0),
            ("Grep", {"pattern": "x", "output_mode": "count"}, 0),
            ("Grep", {"pattern": "x", "output_mode": "content"}, 1),
            ("Read", {"file_path": "/f.py"}, 1),
            ("Read", {"file_path": "/f.py", "offset": 100}, 1),
            ("Read", {"file_path": "/f.py", "offset": 10, "limit": 40}, 0.5),
            ("Read", {"file_path": "/f.py", "limit": 50}, 1),
        ],
        ids=[
            "glob-free",
            "grep-default-paths-free",
            "grep-paths-free",
            "grep-count-free",
            "grep-content-one",
            "read-one",
            "read-offset-only-one",
            "read-short-limit-half",
            "read-50-lines-one",
        ],
    )
    def test_each_call_costs_what_the_rule_says(
        self, hook_module, tmp_path, tool_name, tool_input, cost
    ):
        """A call adds its rule weight to a counter seeded at 3."""
        counter_path = tmp_path / "vow_read_counter_weights.json"
        _seed_counter(counter_path, 3)

        assert self._run(hook_module, counter_path, tool_name, tool_input) == 3 + cost

    @pytest.mark.unit
    def test_free_discovery_never_crosses_the_budget(
        self, hook_module, capsys, tmp_path
    ):
        """At the budget, a Glob passes silently instead of warning."""
        counter_path = tmp_path / "vow_read_counter_weights.json"
        _seed_counter(counter_path, 15)

        self._run(hook_module, counter_path, "Glob", {"pattern": "*"})

        assert capsys.readouterr().out.strip() == ""

    @pytest.mark.unit
    def test_half_read_past_the_budget_warns(self, hook_module, capsys, tmp_path):
        """15 reads plus one short Read is 15.5, which is over 15."""
        counter_path = tmp_path / "vow_read_counter_weights.json"
        _seed_counter(counter_path, 15)

        self._run(hook_module, counter_path, "Read", {"file_path": "/f", "limit": 20})

        ctx = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert "15.5 reads" in ctx["additionalContext"]


class TestIncrementErrorPaths:
    """Feature: counter failures degrade to zero without crashing the agent."""

    @pytest.mark.unit
    def test_counter_owned_by_another_user_is_not_incremented(
        self, hook_module, tmp_path, monkeypatch
    ):
        path = tmp_path / "vow_read_counter_planted.json"
        _seed_counter(path, 4)
        monkeypatch.setattr(hook_module, "fd_owned_by_us", lambda fd: False)
        assert hook_module._atomic_increment(path) == 0
        assert _counter_value(path) == 4

    @pytest.mark.unit
    def test_counter_write_failure_returns_zero_and_warns(
        self, hook_module, tmp_path, monkeypatch, capsys
    ):
        path = tmp_path / "vow_read_counter_full_disk.json"

        def disk_full(fd, length):
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(hook_module.os, "ftruncate", disk_full)
        assert hook_module._atomic_increment(path) == 0
        assert "counter write failed" in capsys.readouterr().err

    @pytest.mark.unit
    def test_unreadable_counter_reads_as_zero(self, hook_module, tmp_path, monkeypatch):
        path = tmp_path / "vow_read_counter_eio.json"
        _seed_counter(path, 6)

        def eio(fd, size):
            raise OSError(errno.EIO, "I/O error")

        monkeypatch.setattr(hook_module.os, "read", eio)
        fd = _os.open(str(path), _os.O_RDWR)
        try:
            assert hook_module._read_state(fd)[0] == 0
        finally:
            _os.close(fd)

    @pytest.mark.unit
    def test_non_object_payload_is_an_internal_error(self, hook_module, capsys):
        with patch("sys.stdin", StringIO("[1, 2]")):
            with pytest.raises(SystemExit) as exc:
                hook_module.main()
        captured = capsys.readouterr()
        assert exc.value.code == 0
        assert captured.out == ""
        assert "internal error" in captured.err


class TestIncrementAndResetShareOneDefinition:
    """The reset must truncate the file the increment writes.

    Two hand-kept copies of the path and session-id helpers held that by
    docstring only; one shared definition holds it by construction.
    """

    @pytest.fixture
    def reset_module(self):
        module_path = Path(__file__).parents[3] / "hooks" / "vow_bounded_reads_reset.py"
        spec = importlib.util.spec_from_file_location(
            "vow_bounded_reads_reset", module_path
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_both_hooks_use_the_shared_helpers(self, hook_module, reset_module):
        shared = sys.modules["shared.vow_utils"]
        assert hook_module._counter_path is shared.read_counter_path
        assert reset_module._counter_path is shared.read_counter_path
        assert hook_module._get_session_id is shared.session_id_from
        assert reset_module._get_session_id is shared.session_id_from


class TestRepeatedIdenticalCallWarning:
    """Feature: warn when a discovery call repeats an earlier identical one.

    As the vow enforcement system
    I want an identical tool_name and tool_input seen twice in a session flagged
    So that the agent reuses the earlier result instead of paying for it again.
    """

    @pytest.fixture
    def reset_module(self):
        """Import vow_bounded_reads_reset via importlib."""
        hooks_path = Path(__file__).resolve().parents[3] / "hooks"
        spec = importlib.util.spec_from_file_location(
            "vow_bounded_reads_reset", hooks_path / "vow_bounded_reads_reset.py"
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["vow_bounded_reads_reset"] = mod
        spec.loader.exec_module(mod)
        return mod

    def _call(self, hook_module, counter_path, tool_name, tool_input, capsys):
        """Run main() once and return the advisory text, or "" when silent."""
        stdin_data = json.dumps(
            {"tool_name": tool_name, "session_id": "rep", "tool_input": tool_input}
        )
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        out = capsys.readouterr().out.strip()
        if not out:
            return ""
        return json.loads(out)["hookSpecificOutput"]["additionalContext"]

    @pytest.mark.unit
    def test_first_call_is_silent_and_identical_second_call_warns(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        args = ("Read", {"file_path": "/a.py"})

        first = self._call(hook_module, counter_path, *args, capsys)
        second = self._call(hook_module, counter_path, *args, capsys)

        assert first == ""
        assert "repeats an earlier" in second
        assert "Reuse the earlier result" in second
        # compaction or a Bash write can make the earlier result unusable
        assert "no longer in context" in second

    @pytest.mark.unit
    def test_different_offset_is_not_a_repeat(self, hook_module, capsys, tmp_path):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        self._call(hook_module, counter_path, "Read", {"file_path": "/a.py"}, capsys)

        later = self._call(
            hook_module,
            counter_path,
            "Read",
            {"file_path": "/a.py", "offset": 200},
            capsys,
        )

        assert later == ""

    @pytest.mark.unit
    def test_same_input_under_another_tool_is_not_a_repeat(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        self._call(hook_module, counter_path, "Grep", {"pattern": "x"}, capsys)

        later = self._call(hook_module, counter_path, "Glob", {"pattern": "x"}, capsys)

        assert later == ""

    @pytest.mark.unit
    def test_key_order_in_tool_input_does_not_hide_a_repeat(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        self._call(
            hook_module, counter_path, "Read", {"file_path": "/a", "limit": 9}, capsys
        )

        later = self._call(
            hook_module, counter_path, "Read", {"limit": 9, "file_path": "/a"}, capsys
        )

        assert "repeats an earlier" in later

    @pytest.mark.unit
    def test_a_repeat_still_counts_against_the_budget(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        for _ in range(3):
            self._call(
                hook_module, counter_path, "Read", {"file_path": "/a.py"}, capsys
            )

        assert _counter_value(counter_path) == 3

    @pytest.mark.unit
    def test_a_repeated_free_call_is_flagged_without_counting(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        self._call(hook_module, counter_path, "Glob", {"pattern": "*.py"}, capsys)

        later = self._call(
            hook_module, counter_path, "Glob", {"pattern": "*.py"}, capsys
        )

        assert "repeats an earlier" in later
        assert _counter_value(counter_path) == 0

    @pytest.mark.unit
    def test_repeat_note_joins_the_budget_warning_in_one_output(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        _seed_counter(counter_path, 15)
        args = ("Read", {"file_path": "/a.py"})
        self._call(hook_module, counter_path, *args, capsys)

        later = self._call(hook_module, counter_path, *args, capsys)

        assert "repeats an earlier" in later
        assert "Bounded discovery vow" in later

    @pytest.mark.unit
    def test_repeat_is_advisory_when_blocking_is_enabled(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """A repeat is not a budget breach, so it never denies the call."""
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        counter_path = tmp_path / "vow_read_counter_rep.json"
        args = ("Read", {"file_path": "/a.py"})
        self._call(hook_module, counter_path, *args, capsys)

        later = self._call(hook_module, counter_path, *args, capsys)

        assert "repeats an earlier" in later

    @pytest.mark.unit
    def test_an_allowed_short_read_past_the_budget_still_gets_its_repeat_note(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """Between the budget and twice it, a short read is allowed and silent.

        The repeat note was printed only at or under the budget, so an
        allowed repeat there said nothing at all (F6).
        """
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        counter_path = tmp_path / "vow_read_counter_rep.json"
        _seed_counter(counter_path, 20)
        args = ("Read", {"file_path": "/a.py", "offset": 1, "limit": 10})
        self._call(hook_module, counter_path, *args, capsys)

        later = self._call(hook_module, counter_path, *args, capsys)

        assert "repeats an earlier" in later

    @pytest.mark.unit
    def test_reset_forgets_earlier_calls(
        self, hook_module, reset_module, capsys, tmp_path
    ):
        """A file edited since the first read is worth reading again."""
        counter_path = tmp_path / "vow_read_counter_rep.json"
        args = ("Read", {"file_path": "/a.py"})
        self._call(hook_module, counter_path, *args, capsys)

        reset_module._atomic_reset(counter_path)
        later = self._call(hook_module, counter_path, *args, capsys)

        assert later == ""

    @pytest.mark.unit
    def test_remembered_calls_are_bounded_and_oldest_is_evicted(
        self, hook_module, capsys, tmp_path
    ):
        counter_path = tmp_path / "vow_read_counter_rep.json"
        total = hook_module._MAX_REMEMBERED_CALLS + 20
        for index in range(total):
            self._call(
                hook_module, counter_path, "Glob", {"pattern": f"p{index}"}, capsys
            )

        newest = self._call(
            hook_module, counter_path, "Glob", {"pattern": f"p{total - 1}"}, capsys
        )
        oldest = self._call(
            hook_module, counter_path, "Glob", {"pattern": "p0"}, capsys
        )

        assert "repeats an earlier" in newest
        assert oldest == ""

    @pytest.mark.unit
    def test_unwritable_state_never_blocks_or_crashes(
        self, hook_module, capsys, tmp_path
    ):
        """A denied counter open on a repeat-tracked call allows it silently.

        The patch is on the hook's own ``secure_open``: patching the global
        ``os.open`` lets main()'s catch-all hide a broken counter handler
        (issue #1304).
        """
        counter_path = tmp_path / "vow_read_counter_rep-err.json"
        stdin_data = json.dumps(
            {
                "tool_name": "Glob",
                "session_id": "rep-err",
                "tool_input": {"pattern": "*"},
            }
        )
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch.object(
                hook_module, "secure_open", side_effect=PermissionError("denied")
            ) as counter_open:
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit) as exc:
                        hook_module.main()

        assert exc.value.code == 0
        counter_open.assert_called_once()
        assert counter_open.call_args.args[0] == counter_path
        captured = capsys.readouterr()
        assert captured.out.strip() == ""
        assert "counter increment failed: denied" in captured.err
        assert not counter_path.exists()

    @pytest.mark.unit
    def test_a_denied_call_is_not_remembered_as_seen(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """The key was recorded before the block, so the retry was told to
        reuse a result that never arrived (IMB-5).
        """
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_deny.json"

        def raw(path: str) -> str:
            stdin_data = json.dumps(
                {
                    "tool_name": "Read",
                    "session_id": "d",
                    "tool_input": {"file_path": path},
                }
            )
            with patch.object(hook_module, "_counter_path", return_value=counter_path):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit):
                        hook_module.main()
            return capsys.readouterr().out

        raw("/a.py")
        assert "deny" in raw("/b.py")

        assert "repeats an earlier" not in raw("/b.py")

    @pytest.mark.unit
    def test_a_targeted_read_past_the_budget_is_allowed(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """Every Read was denied, so a file could not be read before its
        Edit and the agent had to route around the vow (IMB-6).
        """
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 2)
        counter_path = tmp_path / "vow_read_counter_targeted.json"

        def raw(tool_input: dict) -> str:
            stdin_data = json.dumps(
                {"tool_name": "Read", "session_id": "t", "tool_input": tool_input}
            )
            with patch.object(hook_module, "_counter_path", return_value=counter_path):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit):
                        hook_module.main()
            return capsys.readouterr().out

        raw({"file_path": "/a.py"})
        raw({"file_path": "/b.py"})
        assert "deny" in raw({"file_path": "/c.py"})  # 3 > budget 2
        out = raw({"file_path": "/edit_target.py", "offset": 120, "limit": 30})
        assert '"deny"' not in out  # 3.5, inside twice the budget
        assert "deny" in raw({"file_path": "/d.py"})

    @pytest.mark.unit
    def test_targeted_reads_stop_at_twice_the_budget(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """Chunked 49-line reads walked a whole tree past the budget (IMB-6)."""
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_chunks.json"
        outs = []
        for i in range(6):
            stdin_data = json.dumps(
                {
                    "tool_name": "Read",
                    "session_id": "c",
                    "tool_input": {"file_path": f"/f{i}.py", "offset": 1, "limit": 40},
                }
            )
            with patch.object(hook_module, "_counter_path", return_value=counter_path):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit):
                        hook_module.main()
            outs.append(capsys.readouterr().out)
        # 0.5 each: reads 1-4 reach 2.0 (= 2x budget). The 5th goes past it
        # and is the phase's one escape read. The 6th is denied.
        assert all('"deny"' not in o for o in outs[:5])
        assert '"deny"' in outs[5]

    @pytest.mark.unit
    def test_past_twice_the_budget_the_reason_does_not_offer_a_targeted_read(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """The deny reason offered a short read that the same rule then denied."""
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_spent.json"
        counter_path.write_text(json.dumps({"count": 2.0, "escape_used": True}))
        stdin_data = json.dumps(
            {
                "tool_name": "Read",
                "session_id": "s",
                "tool_input": {"file_path": "/target.py", "offset": 1, "limit": 20},
            }
        )
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        out = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert out["permissionDecision"] == "deny"
        assert "limit under" not in out["permissionDecisionReason"]
        assert "Write or Edit resets the count" in out["permissionDecisionReason"]

    @staticmethod
    def _run_read(hook_module, capsys, counter_path, tool_input):
        stdin_data = json.dumps(
            {"tool_name": "Read", "session_id": "e", "tool_input": tool_input}
        )
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        out = capsys.readouterr().out
        return json.loads(out)["hookSpecificOutput"] if out else {}

    @pytest.mark.unit
    def test_past_twice_the_budget_one_short_read_reaches_the_edit_target(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """Past 2x budget no read went through, and an Edit of an unread file
        is refused by the harness, so the session could not reach the edit
        that resets the count (CR4).
        """
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_escape.json"
        counter_path.write_text(json.dumps({"count": 2.0}))
        short = {"offset": 1, "limit": 20}

        first = self._run_read(
            hook_module, capsys, counter_path, {"file_path": "/target.py", **short}
        )
        assert first.get("permissionDecision") != "deny"
        assert "Write or Edit resets the count" in first["additionalContext"]

        for path in ("/other.py", "/third.py"):
            later = self._run_read(
                hook_module, capsys, counter_path, {"file_path": path, **short}
            )
            assert later["permissionDecision"] == "deny"
            assert "limit under" not in later["permissionDecisionReason"]

    @pytest.mark.unit
    def test_escape_read_message_says_reads_are_denied_until_an_edit(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """A variable rename once leaked into this text as 'verdict.denied'."""
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_escape_text.json"
        counter_path.write_text(json.dumps({"count": 2.0}))

        escape = self._run_read(
            hook_module,
            capsys,
            counter_path,
            {"file_path": "/target.py", "offset": 1, "limit": 20},
        )

        assert escape["additionalContext"].endswith("reads are denied until then.")
        assert "verdict." not in escape["additionalContext"]

    @pytest.mark.unit
    def test_past_twice_the_budget_a_full_read_is_told_the_short_read_is_left(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """A denied full read must name the one exit still open, not spend it."""
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_full.json"
        counter_path.write_text(json.dumps({"count": 2.0}))

        full = self._run_read(hook_module, capsys, counter_path, {"file_path": "/a.py"})
        assert full["permissionDecision"] == "deny"
        assert "limit under" in full["permissionDecisionReason"]

        short = self._run_read(
            hook_module,
            capsys,
            counter_path,
            {"file_path": "/a.py", "offset": 1, "limit": 20},
        )
        assert short.get("permissionDecision") != "deny"

    @pytest.mark.unit
    def test_a_denied_read_does_not_raise_the_count(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """Each denied retry pushed the count further past the limit."""
        monkeypatch.setenv("VOW_SHADOW_MODE", "0")
        monkeypatch.setattr(hook_module, "_BUDGET", 1)
        counter_path = tmp_path / "vow_read_counter_retry.json"
        counter_path.write_text(json.dumps({"count": 1.0}))
        for _ in range(3):
            stdin_data = json.dumps(
                {
                    "tool_name": "Read",
                    "session_id": "r",
                    "tool_input": {"file_path": "/x.py"},
                }
            )
            with patch.object(hook_module, "_counter_path", return_value=counter_path):
                with patch("sys.stdin", StringIO(stdin_data)):
                    with pytest.raises(SystemExit):
                        hook_module.main()
            assert '"deny"' in capsys.readouterr().out
        assert json.loads(counter_path.read_text())["count"] == 1.0


@pytest.mark.unit
def test_reset_is_registered_after_a_successful_write() -> None:
    """On PreToolUse the reset fired for a Write that another hook or the
    permission prompt then denied, clearing the budget for nothing (IMB-19).
    """
    hooks = json.loads(
        (Path(__file__).resolve().parents[3] / "hooks" / "hooks.json").read_text()
    )["hooks"]

    def events_running_reset() -> set[str]:
        return {
            event
            for event, groups in hooks.items()
            for group in groups
            for hook in group["hooks"]
            if "vow_bounded_reads_reset" in hook["command"]
        }

    assert events_running_reset() == {"PostToolUse"}


@pytest.mark.unit
def test_subagent_reads_count_against_their_own_budget() -> None:
    """A subagent shares the parent's session_id, so its reads spent the
    parent's budget (IMB-7). The agent_id keeps the two apart.
    """
    hooks_dir = Path(__file__).resolve().parents[3] / "hooks"
    sys.path.insert(0, str(hooks_dir))
    from shared.vow_utils import read_counter_path, session_id_from

    parent = session_id_from({"session_id": "s1"})
    child = session_id_from({"session_id": "s1", "agent_id": "a7"})
    assert parent == "s1"
    assert read_counter_path(child) != read_counter_path(parent)


@pytest.mark.unit
def test_vow_utils_all_lists_every_public_helper_and_no_private_name() -> None:
    """__all__ exported _OFF_VALUES and omitted four public helpers (IMB-18)."""
    import ast

    source = (
        Path(__file__).resolve().parents[3] / "hooks" / "shared" / "vow_utils.py"
    ).read_text()
    tree = ast.parse(source)
    public = {
        node.name
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and not node.name.startswith("_")
    }
    exported = next(
        ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and node.targets[0].id == "__all__"
    )
    assert public <= set(exported)
    assert not [name for name in exported if name.startswith("_")]


@pytest.mark.unit
def test_seen_calls_expire_and_a_repeat_refreshes_them(
    hook_module, tmp_path, capsys
) -> None:
    """The TTL had no test, and a repeat did not refresh it, so a call
    used throughout a long phase aged out mid-phase (IMB-17).

    The calls are kept in the counter's own file, under its TTL.
    """
    import os

    counter = tmp_path / "vow_read_counter_ttl.json"
    ttl = hook_module._COUNTER_TTL_SECONDS
    stdin_data = json.dumps(
        {"tool_name": "Glob", "session_id": "ttl", "tool_input": {"pattern": "*"}}
    )

    def repeated() -> bool:
        with patch.object(hook_module, "_counter_path", return_value=counter):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        return "repeats an earlier" in capsys.readouterr().out

    assert repeated() is False
    old = counter.stat().st_mtime - ttl + 5
    os.utime(counter, (old, old))
    assert repeated() is True
    assert counter.stat().st_mtime > old + 1

    os.utime(counter, (old - 10, old - 10))
    assert repeated() is False


def _run_bash(hook_module, counter: Path, command: str, tool_name: str = "Bash"):
    """Run the hook on one shell command and return what it printed."""
    stdin_data = json.dumps(
        {
            "tool_name": tool_name,
            "session_id": "bash-reads",
            "tool_input": {"command": command},
        }
    )
    with patch.object(hook_module, "_counter_path", return_value=counter):
        with patch("sys.stdin", StringIO(stdin_data)):
            with pytest.raises(SystemExit) as exc:
                hook_module.main()
    assert exc.value.code == 0


class TestShellSearchesCountAgainstTheBudget:
    """
    Feature: Discovery through Bash is priced like the tools it replaces

    On macOS, Linux and WSL, Claude Code leaves Glob and Grep out of the
    default tool set and Claude searches with find and grep through Bash
    (code.claude.com/docs/en/tools-reference#glob-tool-behavior). A vow
    that only watched Read, Grep and Glob let every content search there
    go uncounted.
    """

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "command",
        [
            "cat src/app.py",
            "head -100 src/app.py",
            "tail -n 200 log.txt",
            "sed -n '1,200p' src/app.py",
            'rg -n "def main" src',
            "grep -rn TODO plugins",
            "cd plugins/imbue && rg pattern hooks",
            "nl -ba file.py",
            "rg -n 'foo|bar' src",
            "grep -E 'a;b' file.py",
            "rg -tcss -n pattern src",
            "rg -g'*.c' pattern .",
            # A continued line is one command, not two.
            "rg foo \\\n  --glob '*.py' src",
            # An escaped backslash at a line end continues nothing.
            "ls \\\\\ncat x",
            # rg -L follows symlinks; only grep -L lists files.
            "rg -L foo src",
            # find -exec runs the reader on every match.
            "find . -name '*.py' -exec cat {} \\;",
        ],
    )
    def test_a_content_read_through_bash_costs_one_read(
        self, hook_module, tmp_path, command
    ) -> None:
        counter = tmp_path / "c.json"
        _seed_counter(counter, 3)
        _run_bash(hook_module, counter, command)
        assert _counter_value(counter) == 4

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "command",
        [
            "rg -l pattern src",
            "grep -rl TODO plugins",
            "rg --files-with-matches x .",
            "grep -c x file.py",
            "find . -name '*.py'",
            "ls -la src",
            "rg --files | wc -l",
            "grep -L TODO plugins",
            "find . -name '*.py' -exec ls {} +",
        ],
    )
    def test_a_paths_only_search_through_bash_is_free(
        self, hook_module, tmp_path, command
    ) -> None:
        counter = tmp_path / "c.json"
        _seed_counter(counter, 3)
        _run_bash(hook_module, counter, command)
        assert json.loads(counter.read_text())["count"] == 3

    @pytest.mark.unit
    def test_a_quoted_sed_script_with_a_semicolon_is_one_read(
        self, hook_module, tmp_path
    ) -> None:
        """Operators inside quotes belong to the argument, not the shell."""
        counter = tmp_path / "c.json"
        _seed_counter(counter, 3)
        _run_bash(hook_module, counter, "sed -n '1,400p;500,900p' f.py")
        assert _counter_value(counter) == 4

    @pytest.mark.unit
    def test_a_short_sed_range_costs_half_a_read(self, hook_module, tmp_path) -> None:
        """The Bash form of a targeted Read, priced the same way."""
        counter = tmp_path / "c.json"
        _seed_counter(counter, 3)
        _run_bash(hook_module, counter, "sed -n '10,40p' src/app.py")
        assert json.loads(counter.read_text())["count"] == 3.5

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "command",
        [
            "git status",
            "make test",
            "cat src/app.py && make test",
            "git log | grep fix",
            "sed -i 's/a/b/' f.py",
            "uv run pytest -q",
            # An operator ending a line still separates the next command.
            "cat src/app.py ||\n make test",
            "cd plugins &&\n make test",
            "find . -name '*.pyc' -exec rm {} \\;",
        ],
    )
    def test_a_command_that_is_not_pure_discovery_leaves_the_counter_alone(
        self, hook_module, tmp_path, capsys, command
    ) -> None:
        """Only a command made of discovery steps is judged.

        Blocking `cat x && make test` would stop a build to enforce a read
        budget, and a pipeline filter such as `git log | grep fix` reads
        no file.
        """
        counter = tmp_path / "c.json"
        _seed_counter(counter, 30)
        _run_bash(hook_module, counter, command)
        assert capsys.readouterr().out.strip() == ""
        assert json.loads(counter.read_text()) == {"count": 30}

    @pytest.mark.unit
    def test_a_monitor_command_is_not_counted(self, hook_module, tmp_path) -> None:
        """A `Bash` matcher also delivers Monitor calls (2.1.314)."""
        counter = tmp_path / "c.json"
        _seed_counter(counter, 3)
        _run_bash(hook_module, counter, "tail -f app.log", tool_name="Monitor")
        assert _counter_value(counter) == 3

    @pytest.mark.unit
    def test_a_shell_read_past_the_budget_warns_in_shadow_mode(
        self, hook_module, tmp_path, capsys
    ) -> None:
        counter = tmp_path / "c.json"
        _seed_counter(counter, 15)
        with patch.object(hook_module, "shadow_mode_active", return_value=True):
            _run_bash(hook_module, counter, 'rg -n "x" src')
        ctx = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
        assert "Bounded discovery" in ctx["additionalContext"]


class TestTheHookIsRegisteredForBash:
    """The vow only sees what hooks.json routes to it."""

    @pytest.mark.unit
    def test_the_bounded_reads_matcher_includes_bash(self) -> None:
        hooks_json = Path(__file__).resolve().parents[3] / "hooks" / "hooks.json"
        groups = json.loads(hooks_json.read_text())["hooks"]["PreToolUse"]
        matchers = [
            g["matcher"]
            for g in groups
            if any("vow_bounded_reads.py" in h["command"] for h in g["hooks"])
        ]
        assert matchers == ["Read|Grep|Glob|Bash"]


def test_empty_quoted_argument_is_priced_as_a_read(hook_module):
    """An empty quoted argument is a word, and indexing it raised."""
    weight = hook_module._bash_read_weight('grep -n "" a.py')
    assert weight is not None
    assert weight == hook_module._bash_read_weight("grep -n x a.py")


@pytest.mark.parametrize("command", ["cat a.py 2>&1", "cat a.py 2>&1 | head"])
def test_fd_duplication_keeps_the_read_budgeted(hook_module, command):
    """2>&1 writes no file, so it must not turn a read into a non-read."""
    assert hook_module._bash_read_weight(command) is not None


def test_redirect_to_a_file_is_still_not_a_read(hook_module):
    """A write to a real file is a different action, priced elsewhere."""
    assert hook_module._bash_read_weight("cat a.py > out.txt") is None
