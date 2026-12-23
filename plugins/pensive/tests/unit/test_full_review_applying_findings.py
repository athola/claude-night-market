"""full-review says how to apply findings when the user asks for that.

Session 9c69433b applied every finding of a whole-codebase review from
one context. It compacted twice, three commits were rejected by hooks a
partial pre-check missed, and only the final root suite caught two
regressions. Each assertion anchors on the clause that prevents one of
those, so deleting the clause turns this red.
"""

from __future__ import annotations

from pathlib import Path

COMMAND = Path(__file__).resolve().parents[2] / "commands" / "full-review.md"


def _section() -> str:
    text = COMMAND.read_text()
    assert "## Applying Findings" in text
    return text.split("## Applying Findings", 1)[1].split("\n## ", 1)[0]


def test_it_applies_only_on_request() -> None:
    assert "Only when the user asks for findings to be applied" in _section()


def test_findings_go_to_a_ledger_before_the_first_edit() -> None:
    section = _section()
    assert "ledger" in section
    assert "before the first edit" in section


def test_fixes_fan_out_per_plugin_with_isolation_for_overlap() -> None:
    section = _section()
    assert "Group findings by plugin" in section
    assert 'isolation: "worktree"' in section


def test_each_commit_runs_every_check_the_hooks_run() -> None:
    section = _section()
    for check in ("format", "lint", "type check", "tests"):
        assert check in section


def test_done_means_the_root_suite_matches_its_baseline() -> None:
    section = _section()
    assert "baseline" in section
    assert "root suite" in section
