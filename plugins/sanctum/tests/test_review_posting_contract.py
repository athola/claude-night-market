"""/pr-review and /fix-pr describe how their posts behave.

Each assertion anchors on a clause unique to the passage it guards, so
deleting or reverting that passage turns the test red.
"""

from __future__ import annotations

from pathlib import Path

SANCTUM = Path(__file__).resolve().parents[1]
FIX_PR = SANCTUM / "commands" / "fix-pr.md"
PR_REVIEW = SANCTUM / "commands" / "pr-review.md"
HYGIENE = SANCTUM / "command-modules" / "shared" / "output-hygiene.md"
SUMMARY = (
    SANCTUM
    / "command-modules"
    / "fix-pr-modules"
    / "steps"
    / "6-complete"
    / "summary.md"
)


def test_fix_pr_does_not_promise_an_updated_discussion() -> None:
    """post_findings skips a claimed finding. It never edits the old post.

    The doc said the Discussion was "updated rather than duplicated",
    so a fix landed with no trace on the finding it fixed.
    """
    text = FIX_PR.read_text()
    assert "updated rather than duplicated" not in text
    assert "addDiscussionComment" in text


def test_pr_review_keeps_each_round_in_its_own_file() -> None:
    """A second review round overwrote the first one's only local copy."""
    assert "pr-<NNN>-review-round<N>.md" in PR_REVIEW.read_text()


def test_hygiene_names_the_hook_and_the_backtick_escape() -> None:
    text = HYGIENE.read_text()
    assert "slop_scan_before_post.py" in text
    assert "inside backticks is not scanned" in text


def test_fix_pr_summary_corrects_an_earlier_round_in_the_open() -> None:
    text = SUMMARY.read_text()
    assert "### Correcting an earlier round" in text
    assert "Do not edit the earlier comment" in text
