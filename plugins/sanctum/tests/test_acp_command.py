"""Contract tests for the /acp command.

The command is instructions for the model. Three pushes were once reported
done while CI was red, and a commit was refused for a type error after
lint had passed, so these pin the two steps that answer both: a type check
before the commit and a read of the pushed commit's checks after it.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

COMMAND = Path(__file__).resolve().parents[1] / "commands" / "acp.md"


def _steps() -> dict[str, str]:
    """Return each numbered step's body by its bold heading, in order."""
    text = COMMAND.read_text(encoding="utf-8").split("## Steps", 1)[1]
    parts = re.split(r"^\d+\. \*\*(.+?)\*\*", text, flags=re.MULTILINE)
    return dict(zip(parts[1::2], parts[2::2]))


def _checks(runs: list[tuple[str, str, str | None]]) -> list[str]:
    """Run the step's own filter over a check-runs reply."""
    match = re.search(r"--jq '(.+?)'", _steps()["Read CI"], re.DOTALL)
    assert match, "the Read CI step has no --jq filter"
    reply = {
        "total_count": len(runs),
        "check_runs": [
            {"name": n, "status": s, "conclusion": c, "html_url": f"https://ci/{n}"}
            for n, s, c in runs
        ],
    }
    done = subprocess.run(
        ["jq", "-r", match.group(1)],
        input=json.dumps(reply),
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.splitlines()


def test_the_steps_run_in_order() -> None:
    order = list(_steps())
    assert order.index("Type check") < order.index("Commit")
    assert order.index("Push") < order.index("Read CI") < order.index("Report")


def test_steps_are_numbered_without_a_gap() -> None:
    text = COMMAND.read_text(encoding="utf-8")
    numbers = [int(n) for n in re.findall(r"^(\d+)\. \*\*", text, re.MULTILINE)]
    assert numbers == list(range(1, len(numbers) + 1))


def test_ci_is_read_for_the_pushed_commit() -> None:
    """A branch or PR query can still answer for the commit before."""
    step = _steps()["Read CI"]
    assert "git rev-parse HEAD" in step
    assert "commits/$sha/check-runs" in step


@pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
def test_the_filter_names_every_check_that_has_not_passed() -> None:
    """
    GIVEN checks that passed, failed, were cancelled and are still running
    WHEN the step's filter reads them
    THEN it prints the total and each one that has not passed
    """
    lines = _checks(
        [
            ("lint", "completed", "success"),
            ("deploy", "completed", "skipped"),
            ("root", "completed", "failure"),
            ("slow", "completed", "cancelled"),
            ("build", "in_progress", None),
        ]
    )
    assert lines == [
        "5 checks",
        "root: failure https://ci/root",
        "slow: cancelled https://ci/slow",
        "build: in_progress https://ci/build",
    ]


@pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
def test_an_empty_list_does_not_look_like_a_pass() -> None:
    """Right after a push no check exists yet."""
    assert _checks([]) == ["0 checks"]
    assert _checks([("lint", "completed", "success")]) == ["1 checks"]
    assert "`0 checks`" in _steps()["Read CI"]
