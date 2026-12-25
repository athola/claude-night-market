"""Tests for egregore session start hook."""

from __future__ import annotations

import json
import os
import sys
from io import StringIO

import pytest
import session_identity
from _manifest_utils import consume_stdin
from session_identity import find_claude_ancestor
from session_start_hook import find_manifest, main


def test_find_manifest_in_cwd(tmp_path, monkeypatch):
    """Find manifest when in project root."""
    manifest_path = tmp_path / ".egregore" / "manifest.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text("{}")
    monkeypatch.chdir(tmp_path)
    result = find_manifest()
    assert result == manifest_path


def test_find_manifest_in_subdirectory(tmp_path, monkeypatch):
    """Find manifest when in a subdirectory."""
    manifest_path = tmp_path / ".egregore" / "manifest.json"
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text("{}")
    subdir = tmp_path / "src" / "deep"
    subdir.mkdir(parents=True)
    monkeypatch.chdir(subdir)
    result = find_manifest()
    assert result == manifest_path


def test_find_manifest_not_found(tmp_path, monkeypatch):
    """Return default path when no manifest found."""
    monkeypatch.chdir(tmp_path)
    result = find_manifest()
    assert str(result).endswith(".egregore/manifest.json")


# --- Tests for main() entry point ---


def test_main_no_manifest(tmp_path, monkeypatch, capsys):
    """main() exits 0 with no output when manifest does not exist."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("{}"))
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    assert capsys.readouterr().out == ""


def test_main_no_active_items(tmp_path, monkeypatch, capsys):
    """main() exits 0 with no output when manifest has no active items."""
    manifest = {"work_items": [{"id": "wrk_001", "status": "completed"}]}
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("{}"))
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    assert capsys.readouterr().out == ""


def test_main_with_active_items(tmp_path, monkeypatch, capsys):
    """main() prints hookSpecificOutput JSON when active items exist."""
    manifest = {
        "work_items": [
            {
                "id": "wrk_042",
                "status": "active",
                "pipeline_stage": "build",
                "pipeline_step": "compile",
            }
        ]
    }
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("{}"))
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    output = json.loads(capsys.readouterr().out)
    assert "hookSpecificOutput" in output
    hook_output = output["hookSpecificOutput"]
    assert hook_output["hookEventName"] == "SessionStart"
    assert "wrk_042" in hook_output["additionalContext"]
    assert "build" in hook_output["additionalContext"]
    assert "compile" in hook_output["additionalContext"]


def test_main_corrupt_manifest(tmp_path, monkeypatch, capsys):
    """main() exits 0 gracefully when manifest contains invalid JSON."""
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text("not valid json {{")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("{}"))
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    assert capsys.readouterr().out == ""


def test_consume_stdin_swallows_a_malformed_payload(monkeypatch):
    """A hook that discards its payload still survives bad input.

    GIVEN stdin holding something that is not JSON
    WHEN the hook consumes and discards it
    THEN stdin is drained, so nothing downstream reads the payload back
        and the hook reaches its own logic

    Draining is the observable half. A version that swallowed the error
    without reading would leave the bytes for whatever reads next.
    """
    stdin = StringIO("{{not json")
    monkeypatch.setattr("sys.stdin", stdin)

    consume_stdin()

    assert stdin.read() == ""


# --- The watchdog must see an interactive session (SB-1) ---


def _active_project(tmp_path, monkeypatch):
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(
        json.dumps({"work_items": [{"id": "wrk_1", "status": "active"}]})
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("{}"))
    return egregore_dir / "pid"


def test_the_claude_ancestor_is_found_past_the_hook_shell():
    """The hook runs under a shell, so the session is a grandparent."""
    table = {
        300: (200, "python3", "python3 session_start_hook.py"),
        200: (100, "sh", "sh -c python3 session_start_hook.py"),
        100: (1, "claude", "claude"),
    }
    assert find_claude_ancestor(300, probe=table.get) == 100


def test_a_claude_behind_a_node_shim_is_recognized():
    """An npm install runs claude as `node /path/to/claude`."""
    table = {200: (150, "node", "node /usr/lib/node_modules/.bin/claude --resume")}
    assert find_claude_ancestor(200, probe=table.get) == 200


def test_a_native_install_binary_is_recognized():
    """A native install is named after its version, e.g. 2.1.346."""
    table = {200: (150, "2.1.346", "/home/u/.local/share/claude/versions/2.1.346 -p")}
    assert find_claude_ancestor(200, probe=table.get) == 200


def test_a_claude_path_late_in_a_shell_command_is_not_the_session():
    """Only the program and its first operand identify claude."""
    table = {
        200: (100, "bash", "/bin/bash -c cp x /tmp/claude && true"),
        100: (1, "systemd", "/usr/lib/systemd/systemd --user"),
    }
    assert find_claude_ancestor(200, probe=table.get) is None


def test_no_claude_ancestor_yields_none():
    """A hook run outside a session has nothing to record."""
    table = {200: (100, "sh", "sh"), 100: (1, "init", "/sbin/init")}
    assert find_claude_ancestor(200, probe=table.get) is None


def test_an_interactive_session_with_active_work_records_its_pid(tmp_path, monkeypatch):
    """Record the pid an interactive session would otherwise hide.

    Without it the watchdog launched a second session on the same
    manifest while the interactive one was still working it.
    """
    pidfile = _active_project(tmp_path, monkeypatch)
    monkeypatch.setattr(session_identity, "find_claude_ancestor", lambda _pid: 4242)
    with pytest.raises(SystemExit):
        main()
    assert pidfile.read_text() == "4242\n"


def test_a_live_recorded_session_is_not_overwritten(tmp_path, monkeypatch):
    """The watchdog-launched session owns the pidfile while it lives."""
    pidfile = _active_project(tmp_path, monkeypatch)
    pidfile.write_text("1111\n")
    monkeypatch.setattr(session_identity, "find_claude_ancestor", lambda _pid: 4242)
    monkeypatch.setattr(
        session_identity, "ps_probe", lambda _pid: (1, "claude", "claude -p")
    )
    with pytest.raises(SystemExit):
        main()
    assert pidfile.read_text() == "1111\n"


def test_a_dead_recorded_session_is_replaced(tmp_path, monkeypatch):
    """A pidfile left by a crash names nobody and is taken over."""
    pidfile = _active_project(tmp_path, monkeypatch)
    pidfile.write_text("1111\n")
    monkeypatch.setattr(session_identity, "find_claude_ancestor", lambda _pid: 4242)
    monkeypatch.setattr(session_identity, "ps_probe", lambda _pid: None)
    with pytest.raises(SystemExit):
        main()
    assert pidfile.read_text() == "4242\n"


def test_a_recorded_pid_reused_by_another_program_is_replaced(tmp_path, monkeypatch):
    """A live pid that is not claude is one the watchdog would discard.

    This test process is alive and is not claude, as after a reboot.
    """
    pidfile = _active_project(tmp_path, monkeypatch)
    pidfile.write_text(f"{os.getpid()}\n")
    monkeypatch.setattr(session_identity, "find_claude_ancestor", lambda _pid: 4242)
    with pytest.raises(SystemExit):
        main()
    assert pidfile.read_text() == "4242\n"


@pytest.mark.parametrize("same_process", [True, False])
def test_a_marked_pid_is_judged_by_its_start_mark(tmp_path, monkeypatch, same_process):
    """The watchdog records a start mark for an agent of any name.

    This test process stands in for that agent. A matching mark keeps the
    file; another mark means the pid was reused.
    """
    pidfile = _active_project(tmp_path, monkeypatch)
    mark = session_identity.start_mark(os.getpid()) if same_process else "earlier"
    recorded = f"{os.getpid()}\n{mark}\n"
    pidfile.write_text(recorded)
    monkeypatch.setattr(session_identity, "find_claude_ancestor", lambda _pid: 4242)
    with pytest.raises(SystemExit):
        main()
    assert pidfile.read_text() == (recorded if same_process else "4242\n")


def test_the_mark_falls_back_to_ps_where_there_is_no_proc(monkeypatch):
    """On macOS, which has no /proc, ps reports the start time."""
    monkeypatch.setattr(session_identity.sys, "platform", "darwin")
    assert session_identity.start_mark(os.getpid()).endswith(
        tuple(str(year) for year in range(2020, 2100))
    )
    assert session_identity.start_mark(2**22 + 1) == ""


@pytest.mark.parametrize("columns", ["20", "80"])
def test_ps_probe_reads_a_real_process(monkeypatch, columns):
    """Every other test injects the probe; this one runs ps.

    ps cuts args at COLUMNS, or at 80 on a CI runner, which hid the program
    name behind a long install path.
    """
    monkeypatch.setenv("COLUMNS", columns)
    info = session_identity.ps_probe(os.getpid())
    assert info is not None
    ppid, comm, args = info
    assert ppid == os.getppid()
    assert comm
    assert sys.argv[-1] in args


def test_no_active_work_records_no_pid(tmp_path, monkeypatch):
    """With nothing to resume the watchdog has nothing to guard."""
    egregore_dir = tmp_path / ".egregore"
    egregore_dir.mkdir()
    (egregore_dir / "manifest.json").write_text(json.dumps({"work_items": []}))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sys.stdin", StringIO("{}"))
    monkeypatch.setattr(session_identity, "find_claude_ancestor", lambda _pid: 4242)
    with pytest.raises(SystemExit):
        main()
    assert not (egregore_dir / "pid").exists()
