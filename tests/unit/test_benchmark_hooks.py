"""The hook table in docs/performance/hooks.md covers every hook.

It once listed 7 hooks, with timeouts that had since changed, while 71 were
registered. Times depend on the machine, so only names and timeouts are
checked here.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "benchmark_hooks", ROOT / "scripts" / "benchmark_hooks.py"
)
assert _SPEC is not None and _SPEC.loader is not None
bench = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bench)


def test_the_document_lists_every_hook_with_its_timeout() -> None:
    text = (ROOT / "docs" / "performance" / "hooks.md").read_text(encoding="utf-8")
    listed = {
        (m[1], m[2], int(m[3]))
        for m in re.finditer(
            r"^\| (\w+) \| ([\w./-]+) \| .* \| (\d+)s(?:, async)? \|$", text, re.M
        )
    }
    registered = {
        (
            row["event"],
            f"{row['plugin']}/{bench.script_name(row['command'])}",
            row["timeout"],
        )
        for row in bench.registered()
    }
    assert listed == registered, "run scripts/benchmark_hooks.py and update the table"


@pytest.mark.parametrize(
    ("event", "matcher", "expected"),
    [
        ("PreToolUse", "Edit|Write|MultiEdit", {"tool_name": "Write"}),
        (
            "PreToolUse",
            "mcp__.*(github|gitlab).*",
            {"tool_name": "mcp__github__create_issue"},
        ),
        ("SessionStart", "startup", {"source": "startup"}),
        ("UserPromptSubmit", "", {"prompt": "add a feature"}),
    ],
)
def test_a_payload_fits_its_event(
    event: str, matcher: str, expected: dict[str, str], tmp_path: Path
) -> None:
    data = bench.payload({"event": event, "matcher": matcher}, tmp_path)
    assert data["hook_event_name"] == event
    assert expected.items() <= data.items()


def test_the_users_own_directories_are_not_used(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GIVEN a hook that writes to its home and working directory
    WHEN it is measured
    THEN the files land in the throwaway workspace
    """
    monkeypatch.setenv("HOME", str(tmp_path / "real-home"))
    work = tmp_path / "work"
    work.mkdir()
    bench.make_workspace(work)
    row = {
        "plugin": "p",
        "root": tmp_path,
        "event": "Stop",
        "matcher": "",
        "command": 'touch "$HOME/h" w "$CLAUDE_CONFIG_DIR/c"',
    }
    assert bench.measure(row, 1, work) > 0
    assert (work / "home" / "h").exists()
    assert (work / "home" / ".claude" / "c").exists()
    assert (work / "repo" / "w").exists()
    assert not (tmp_path / "real-home").exists()
