"""The GitHub side of the discussion reconciliation gate.

test_reconcile_discussions.py keeps to the commit-log side. These tests
cross the seam with ``subprocess.run`` replaced, because what goes wrong
here is local: reading ``gh --paginate`` output, which is one JSON
document per page back to back, and choosing which mutations to send.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "reconcile_discussions.py"


def _load():
    spec = importlib.util.spec_from_file_location("reconcile_discussions_gh", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rd = _load()


def _page(*numbers: int) -> str:
    nodes = [{"number": n} for n in numbers]
    return json.dumps({"data": {"repository": {"discussions": {"nodes": nodes}}}})


def _pending(number: int = 7) -> dict[str, Any]:
    return {"number": number, "id": f"D_{number}", "commits": [("abc1234", "fix x")]}


def test_fetch_board_joins_every_paginated_page() -> None:
    """GIVEN gh prints two pages back to back with whitespace between
    WHEN the board is fetched
    THEN nodes from both pages are returned in order
    """
    stdout = _page(1, 2) + "\n" + _page(3) + "\n"
    with patch.object(rd.subprocess, "run", return_value=MagicMock(stdout=stdout)):
        board = rd.fetch_board()

    assert [d["number"] for d in board] == [1, 2, 3]


def test_fetch_board_reads_pages_with_no_separator() -> None:
    """GIVEN two pages with nothing between them
    WHEN the board is fetched
    THEN the second page is still read
    """
    stdout = _page(1) + _page(2)
    with patch.object(rd.subprocess, "run", return_value=MagicMock(stdout=stdout)):
        board = rd.fetch_board()

    assert [d["number"] for d in board] == [1, 2]


def test_dry_run_writeback_calls_gh_never() -> None:
    """GIVEN a pending discussion and --dry-run
    WHEN write-back is applied
    THEN nothing is sent and the discussion is still counted
    """
    with patch.object(rd.subprocess, "run") as run:
        done = rd.apply_writeback([_pending()], close=True, dry_run=True)

    assert done == 1
    run.assert_not_called()


def test_writeback_comments_then_closes() -> None:
    """GIVEN a pending discussion and close=True
    WHEN write-back is applied
    THEN a comment citing the commit is posted, then the discussion closed
    """
    with patch.object(rd.subprocess, "run") as run:
        done = rd.apply_writeback([_pending()], close=True, dry_run=False)

    assert done == 1
    comment, close = (c.args[0] for c in run.call_args_list)
    assert "addDiscussionComment" in " ".join(comment)
    assert "id=D_7" in comment
    assert any(a.startswith("body=") and "abc1234" in a for a in comment)
    assert "closeDiscussion" in " ".join(close)


def test_writeback_without_close_leaves_the_discussion_open() -> None:
    """GIVEN close=False (--no-close)
    WHEN write-back is applied
    THEN only the comment mutation is sent
    """
    with patch.object(rd.subprocess, "run") as run:
        rd.apply_writeback([_pending()], close=False, dry_run=False)

    assert run.call_count == 1
    assert "closeDiscussion" not in " ".join(run.call_args.args[0])


@pytest.mark.parametrize(
    "error", [FileNotFoundError("gh"), subprocess.CalledProcessError(1, "gh")]
)
def test_main_exits_two_when_the_board_is_unreachable(
    error: Exception, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN gh is missing or fails
    WHEN the gate runs
    THEN it exits 2, apart from the 0/1 gate verdicts, and says why
    """
    with patch.object(rd, "fetch_board", side_effect=error):
        assert rd.main([]) == 2

    assert "could not reach the discussion board" in capsys.readouterr().err


def _run_main(argv: list[str]) -> tuple[int, MagicMock]:
    """Run the gate over one finding a commit resolved and nobody answered."""
    board = [
        {
            "number": 9,
            "title": "[PR Finding] x",
            "closed": False,
            "id": "D_9",
            "comments": {"nodes": []},
        }
    ]
    log = f"abc1234{rd.FIELD_SEP}fix x\n\nAddresses-Discussion: #9{rd.RECORD_SEP}"
    with (
        patch.object(rd, "fetch_board", return_value=board),
        patch.object(rd, "read_commit_log", return_value=log),
        patch.object(rd, "apply_writeback") as apply,
    ):
        return rd.main(argv), apply


def test_without_apply_a_pending_writeback_fails_the_gate() -> None:
    """GIVEN a finding a commit resolved and no comment on it
    WHEN the gate runs without --apply
    THEN it exits 1 and writes nothing
    """
    code, apply = _run_main([])

    assert code == 1
    apply.assert_not_called()


def test_apply_writes_back_and_exits_zero() -> None:
    """GIVEN the same pending write-back
    WHEN the gate runs with --apply
    THEN write-back runs with closing on, and the gate exits 0
    """
    code, apply = _run_main(["--apply"])

    assert code == 0
    assert apply.call_args.kwargs == {"close": True, "dry_run": False}


def test_apply_no_close_passes_close_false() -> None:
    """GIVEN --apply --no-close
    WHEN the gate runs
    THEN write-back is told to leave the discussion open
    """
    _, apply = _run_main(["--apply", "--no-close"])

    assert apply.call_args.kwargs["close"] is False


def test_apply_dry_run_keeps_the_failing_verdict() -> None:
    """GIVEN the same pending write-back
    WHEN the gate runs with --apply --dry-run
    THEN nothing was written, so the gate still fails
    """
    code, _ = _run_main(["--apply", "--dry-run"])

    assert code == 1


def test_json_report_lists_numbers_and_exit(capsys: pytest.CaptureFixture[str]) -> None:
    """GIVEN a pending write-back
    WHEN the gate runs with --json
    THEN the report names the discussion and the failing exit code
    """
    code, _ = _run_main(["--json"])

    assert code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["needs_writeback"] == [9]
    assert report["exit"] == 1
