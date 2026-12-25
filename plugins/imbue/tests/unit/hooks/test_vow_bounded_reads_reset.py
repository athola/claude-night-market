"""Tests for vow_bounded_reads_reset hook.

Feature: Reset the bounded-reads counter when implementation starts.

As a Night Market Flow vow enforcement system
I want a minimal reset script triggered by Write/Edit/MultiEdit
So that the read counter is cleared without the full vow_bounded_reads
parsing overhead.
"""

from __future__ import annotations

import importlib.util
import json
import os as _os
import stat
import sys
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


def _make_input(tool_name="Write", session_id="test-reset-session"):
    return json.dumps(
        {
            "tool_name": tool_name,
            "session_id": session_id,
            "tool_input": {"file_path": "/some/file.py"},
        }
    )


class TestCounterReset:
    """Feature: Counter file is truncated to zero on write-tool trigger.

    As the hook
    I want to reset the per-session counter file to zero
    So that the next read phase starts fresh.
    """

    @pytest.mark.unit
    def test_reset_zeroes_existing_counter(self, hook_module, tmp_path):
        """
        Scenario: Counter file is reset to zero when write tool fires
        Given a session with 10 reads already counted
        When the reset hook fires on a Write call
        Then the counter file contains count=0
        """
        counter_path = tmp_path / "vow_read_counter_test-reset-session.json"
        counter_path.write_text('{"count": 10}')
        counter_path.chmod(0o600)

        stdin_data = _make_input(tool_name="Write", session_id="test-reset-session")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit) as exc:
                    hook_module.main()
        assert exc.value.code == 0
        data = json.loads(counter_path.read_text())
        assert data["count"] == 0

    @pytest.mark.unit
    def test_reset_creates_counter_file_when_missing(self, hook_module, tmp_path):
        """
        Scenario: Counter file is created if it does not exist
        Given no prior counter file for the session
        When the reset hook fires
        Then a counter file with count=0 is created
        """
        counter_path = tmp_path / "vow_read_counter_no-prior.json"
        assert not counter_path.exists()

        stdin_data = _make_input(session_id="no-prior")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit) as exc:
                    hook_module.main()
        assert exc.value.code == 0
        assert counter_path.exists()
        data = json.loads(counter_path.read_text())
        assert data["count"] == 0

    @pytest.mark.unit
    def test_reset_file_has_restrictive_permissions(self, hook_module, tmp_path):
        """
        Scenario: Reset counter file uses 0o600 permissions
        Given the reset hook fires
        When the counter file is written
        Then its mode is 0o600
        """
        counter_path = tmp_path / "vow_read_counter_perms-reset.json"
        stdin_data = _make_input(session_id="perms-reset")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        mode = stat.S_IMODE(counter_path.stat().st_mode)
        assert mode == 0o600, f"expected 0o600, got {oct(mode)}"

    @pytest.mark.unit
    def test_reset_emits_no_stdout(self, hook_module, capsys, tmp_path):
        """
        Scenario: Reset hook produces no stdout output
        Given any write-tool call
        When the reset hook fires
        Then no JSON or text is written to stdout
        """
        counter_path = tmp_path / "vow_read_counter_silent-reset.json"
        stdin_data = _make_input(session_id="silent-reset")
        with patch.object(hook_module, "_counter_path", return_value=counter_path):
            with patch("sys.stdin", StringIO(stdin_data)):
                with pytest.raises(SystemExit):
                    hook_module.main()
        captured = capsys.readouterr()
        assert captured.out.strip() == ""


class TestSessionIdResolution:
    """Feature: Session ID is resolved from stdin then env var then default.

    As the hook
    I want consistent session ID resolution
    So that the reset targets the correct per-session counter file.
    """

    @pytest.mark.unit
    def test_session_id_from_stdin(self, hook_module):
        """Scenario: Session ID taken from stdin JSON when present."""
        assert hook_module._get_session_id({"session_id": "s-001"}) == "s-001"

    @pytest.mark.unit
    def test_session_id_falls_back_to_env_var(self, hook_module):
        """Scenario: Env var used when stdin session_id is absent."""
        with patch.dict("os.environ", {"CLAUDE_SESSION_ID": "env-s-001"}):
            assert hook_module._get_session_id({}) == "env-s-001"

    @pytest.mark.unit
    def test_session_id_falls_back_to_process_scope(self, hook_module):
        """Scenario: Falls back to a per-process token when no source available.

        Issue #580: the reset hook must compute the same process-scoped
        fallback as the increment hook so both target the same counter
        file. A fixed 'default' name made all sessions share one counter.
        """
        env = {k: v for k, v in _os.environ.items() if k != "CLAUDE_SESSION_ID"}
        with patch.dict("os.environ", env, clear=True):
            sid = hook_module._get_session_id({})
        assert sid != "default"
        assert str(_os.getppid()) in sid


class TestMalformedInput:
    """Feature: Reset hook survives malformed or missing stdin.

    As the hook
    I want fail-safe behavior on bad input
    So that a broken stdin payload never interrupts an agent session.
    """

    @pytest.mark.unit
    def test_malformed_json_exits_cleanly(self, hook_module, capsys):
        """Scenario: Non-JSON stdin does not crash the hook."""
        with patch("sys.stdin", StringIO("not valid json")):
            with pytest.raises(SystemExit) as exc:
                hook_module.main()
        assert exc.value.code == 0
        assert capsys.readouterr().out.strip() == ""

    @pytest.mark.unit
    def test_empty_stdin_exits_cleanly(self, hook_module, capsys):
        """Scenario: Empty stdin does not crash the hook."""
        with patch("sys.stdin", StringIO("")):
            with pytest.raises(SystemExit) as exc:
                hook_module.main()
        assert exc.value.code == 0


class TestCorruptFileRecovery:
    """Feature: _atomic_reset recovers when the counter file is corrupt.

    As the Night Market Flow vow enforcement system
    I want reset to overwrite garbage in the counter file
    So that a corrupt state from a prior crashed write is healed
    on the next Write/Edit cycle.
    """

    @pytest.mark.unit
    def test_atomic_reset_overwrites_corrupt_file(self, hook_module, tmp_path):
        """
        Scenario: Counter file containing invalid JSON is reset cleanly
        Given a counter file containing garbage bytes
        When _atomic_reset is called
        Then the file now contains a valid {"count": 0} document
        And the operation does not raise
        """
        path = tmp_path / "vow_read_counter_corrupt_reset.json"
        path.write_bytes(b"{not valid json")
        hook_module._atomic_reset(path)
        parsed = json.loads(path.read_bytes())
        assert parsed == {"count": 0}

    @pytest.mark.unit
    def test_atomic_reset_overwrites_truncated_file(self, hook_module, tmp_path):
        """
        Scenario: Counter file with partial bytes (interrupted write) is reset
        Given a counter file containing partial JSON
        When _atomic_reset is called
        Then the file is overwritten with the canonical zero state
        """
        path = tmp_path / "vow_read_counter_partial_reset.json"
        path.write_bytes(b'{"count": 4')  # missing closing brace
        hook_module._atomic_reset(path)
        parsed = json.loads(path.read_bytes())
        assert parsed == {"count": 0}


class TestResetFlockObservability:
    """Mirror the increment-side flock visibility tests on the reset path.

    The corrupt-file tests above pass against any implementation that
    overwrites garbage with a valid document. They do not exercise the
    locking contract the reset hook actually relies on. These tests
    target the flock branch directly so a regression that drops the
    lock (or its observability) fails immediately.
    """

    @pytest.mark.unit
    def test_flock_failure_emits_stderr_warning_on_reset(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """
        Scenario: flock acquisition raises during _atomic_reset
        Given a system where _fcntl.flock raises OSError(EACCES)
        When _atomic_reset is called
        Then a stderr line names "flock unavailable on reset"
        And the function still completes without raising
        And the counter is reset to zero via the unlocked path.
        """
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("fcntl unavailable on this platform")

        path = tmp_path / "vow_read_counter_flock_reset.json"
        path.write_bytes(b'{"count": 7}')

        original_flock = _vow_utils(hook_module)._fcntl.flock
        call_log = []

        def fake_flock(fd, op):
            call_log.append(op)
            # Raise on LOCK_EX, allow LOCK_UN to proceed (so finally
            # cleanup mirrors real behavior).
            if op == _vow_utils(hook_module)._fcntl.LOCK_EX:
                raise OSError(13, "Permission denied (simulated)")
            return original_flock(fd, op)

        monkeypatch.setattr(_vow_utils(hook_module)._fcntl, "flock", fake_flock)

        hook_module._atomic_reset(path)

        captured = capsys.readouterr()
        assert "flock unavailable on" in captured.err and "reset" in captured.err, (
            f"reset path must surface flock failures with the same loud "
            f"signal as the increment path; got: {captured.err!r}"
        )
        # The unlocked-fallback truncate must still produce a valid
        # zero document so the reset contract is not silently dropped.
        assert json.loads(path.read_bytes()) == {"count": 0}

    @pytest.mark.unit
    def test_flock_runtimeerror_also_emits_stderr_warning(
        self, hook_module, capsys, tmp_path, monkeypatch
    ):
        """
        Scenario: flock raises a non-OSError condition on reset
        Given some FUSE/Windows-shim layer raises RuntimeError
        When _atomic_reset is called
        Then the warning still fires (broadened except clause).

        Regression: a narrow ``except OSError`` would let the error
        propagate to the outer handler and lose the specific
        "flock unavailable on reset" signal.
        """
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("fcntl unavailable on this platform")

        path = tmp_path / "vow_read_counter_flock_rt_reset.json"
        path.write_bytes(b'{"count": 3}')

        original_flock = _vow_utils(hook_module)._fcntl.flock

        def fake_flock(fd, op):
            if op == _vow_utils(hook_module)._fcntl.LOCK_EX:
                raise RuntimeError("simulated FUSE-layer failure")
            return original_flock(fd, op)

        monkeypatch.setattr(_vow_utils(hook_module)._fcntl, "flock", fake_flock)

        hook_module._atomic_reset(path)

        captured = capsys.readouterr()
        assert "flock unavailable on" in captured.err, (
            f"non-OSError flock failures must also be surfaced; got: {captured.err!r}"
        )
        assert json.loads(path.read_bytes()) == {"count": 0}


class TestResetRefusesForeignFiles:
    """Feature: the reset never writes through a file it does not own."""

    @pytest.mark.unit
    def test_counter_owned_by_another_user_is_left_alone(
        self, hook_module, tmp_path, monkeypatch
    ):
        path = tmp_path / "vow_read_counter_planted.json"
        path.write_bytes(b'{"count": 9}')
        monkeypatch.setattr(hook_module, "fd_owned_by_us", lambda fd: False)
        hook_module._atomic_reset(path)
        assert path.read_bytes() == b'{"count": 9}'

    @pytest.mark.unit
    @pytest.mark.skipif(
        not hasattr(_os, "O_NOFOLLOW"), reason="symlink hardening is POSIX-only"
    )
    def test_symlinked_counter_path_is_refused_with_a_warning(
        self, hook_module, tmp_path, capsys
    ):
        victim = tmp_path / "victim.txt"
        victim.write_text("precious")
        link = tmp_path / "vow_read_counter_link.json"
        link.symlink_to(victim)
        hook_module._atomic_reset(link)
        assert victim.read_text() == "precious"
        assert "counter reset failed" in capsys.readouterr().err

    @pytest.mark.unit
    def test_write_failure_warns_and_does_not_raise(
        self, hook_module, tmp_path, monkeypatch, capsys
    ):
        path = tmp_path / "vow_read_counter_full_disk.json"

        def disk_full(fd, data):
            raise OSError(28, "No space left on device")

        monkeypatch.setattr(hook_module.os, "write", disk_full)
        hook_module._atomic_reset(path)
        assert "counter reset failed" in capsys.readouterr().err

    @pytest.mark.unit
    def test_unlock_failure_is_reported(
        self, hook_module, tmp_path, monkeypatch, capsys
    ):
        if not _vow_utils(hook_module)._HAS_FCNTL:
            pytest.skip("fcntl unavailable on this platform")
        original_flock = _vow_utils(hook_module)._fcntl.flock

        def fail_unlock(fd, op):
            if op == _vow_utils(hook_module)._fcntl.LOCK_UN:
                raise OSError(5, "I/O error (simulated)")
            return original_flock(fd, op)

        monkeypatch.setattr(_vow_utils(hook_module)._fcntl, "flock", fail_unlock)
        hook_module._atomic_reset(tmp_path / "vow_read_counter_unlock.json")
        assert "flock unlock failed" in capsys.readouterr().err


class TestResetEntryPointErrors:
    """Feature: a payload of the wrong shape never crashes the agent."""

    @pytest.mark.unit
    def test_non_object_payload_is_an_internal_error(self, hook_module, capsys):
        with patch("sys.stdin", StringIO("[1, 2]")):
            with pytest.raises(SystemExit) as exc:
                hook_module.main()
        captured = capsys.readouterr()
        assert exc.value.code == 0
        assert captured.out == ""
        assert "internal error" in captured.err


class TestResetErrorsAreReportedOnce:
    """An I/O failure is a routine warning; a bug is an internal error."""

    @pytest.mark.unit
    def test_an_open_failure_is_reported_as_a_reset_failure(
        self, hook_module, tmp_path, capsys
    ) -> None:
        with patch.object(hook_module, "secure_open", side_effect=OSError("ELOOP")):
            hook_module._atomic_reset(tmp_path / "counter.json")

        assert "counter reset failed: ELOOP" in capsys.readouterr().err

    @pytest.mark.unit
    def test_a_programming_error_is_not_dressed_as_a_reset_failure(
        self, hook_module, tmp_path
    ) -> None:
        """The middle catch-all reported a TypeError with the I/O wording."""
        with patch.object(hook_module, "secure_open", side_effect=TypeError("bug")):
            with pytest.raises(TypeError):
                hook_module._atomic_reset(tmp_path / "counter.json")


def _run_reset(hook_module, counter: Path, payload: dict) -> None:
    with patch.object(hook_module, "_counter_path", return_value=counter):
        with patch("sys.stdin", StringIO(json.dumps(payload))):
            with pytest.raises(SystemExit):
                hook_module.main()


class TestABashEditResetsTheCounter:
    """
    Feature: Editing through Bash ends a discovery phase too

    The increment hook counts Bash reads, so a session that edits with
    `sed -i` or a heredoc must also be able to reset. Claude Code reports
    what a Bash command changed in tool_response.bashEditDiff.changedFiles
    (2.1.269+, recorded in auto and bypassPermissions modes or when
    bashEditDiffEnabled is set).
    """

    @pytest.mark.unit
    def test_a_bash_command_that_changed_files_resets(
        self, hook_module, tmp_path
    ) -> None:
        counter = tmp_path / "c.json"
        counter.write_text(json.dumps({"count": 12}))
        counter.chmod(0o600)
        _run_reset(
            hook_module,
            counter,
            {
                "tool_name": "Bash",
                "session_id": "s",
                "tool_response": {
                    "bashEditDiff": {"changedFiles": ["/repo/src/app.py"]}
                },
            },
        )
        assert json.loads(counter.read_text())["count"] == 0

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "tool_response",
        [
            {"stdout": "ok"},
            {"bashEditDiff": {"changedFiles": []}},
            {"bashEditDiff": {"skipped": True}},
            "plain text",
        ],
    )
    def test_a_bash_command_that_changed_nothing_leaves_the_counter(
        self, hook_module, tmp_path, tool_response
    ) -> None:
        counter = tmp_path / "c.json"
        counter.write_text(json.dumps({"count": 12}))
        counter.chmod(0o600)
        _run_reset(
            hook_module,
            counter,
            {"tool_name": "Bash", "session_id": "s", "tool_response": tool_response},
        )
        assert json.loads(counter.read_text())["count"] == 12

    @pytest.mark.unit
    def test_the_reset_is_registered_for_bash(self) -> None:
        hooks_json = Path(__file__).resolve().parents[3] / "hooks" / "hooks.json"
        groups = json.loads(hooks_json.read_text())["hooks"]["PostToolUse"]
        matchers = [
            g["matcher"]
            for g in groups
            if any("vow_bounded_reads_reset.py" in h["command"] for h in g["hooks"])
        ]
        assert matchers == ["Write|Edit|MultiEdit|Bash"]
