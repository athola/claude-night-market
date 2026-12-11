"""Checks a reviewer runs before posting, and an author runs before fixing.

Reviews of two sets of stacked merge requests went wrong in ways the
existing checks did not catch:
- suggestions were posted that called a helper that did not exist;
- a posted fix did not clear the symptom;
- claims were checked against a target branch that had moved;
- suggestions were posted on merge requests that had already merged;
- a second session posted overlapping suggestions.
Authors addressing the threads hit a related set:
- two suggestions for one defect;
- suggestions applied in the UI with no test;
- a CI timeout read as a regression.

The script checks live in post_formal_review.py and its tests. These tests
hold the prose checks. Nothing imports these documents, so a deleted
passage would fail silently. Each test anchors on a clause unique to the
passage it guards.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
PR_REVIEW = PLUGIN_ROOT / "skills" / "pr-review-playbook"
PRE_POST = PR_REVIEW / "modules" / "pre-post-checks.md"
SUGGESTIONS = PR_REVIEW / "modules" / "suggestion-comments.md"
FIX_PR = PLUGIN_ROOT / "command-modules" / "fix-pr-modules"
ADDRESSING = FIX_PR / "addressing-suggestions.md"


def _text(path: Path) -> str:
    """Collapse whitespace and case so a reflow cannot break an anchor."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8")).lower()


class TestPrePostChecksAreWired:
    def test_the_module_is_listed_in_the_skill_frontmatter(self) -> None:
        head = (PR_REVIEW / "SKILL.md").read_text(encoding="utf-8").split("---")[1]
        assert "modules/pre-post-checks.md" in head

    def test_the_skill_body_points_at_it(self) -> None:
        body = _text(PR_REVIEW / "SKILL.md").split("---", 2)[2]
        assert "`modules/pre-post-checks.md`" in body

    def test_the_suggestion_module_points_at_it(self) -> None:
        assert "pre-post-checks.md" in _text(SUGGESTIONS)


@pytest.mark.parametrize(
    "clause",
    [
        # A claim true at the MR's base can be false where it will land.
        "check each claim at the tip of the target branch",
        "record the commit each finding was checked at",
        # A suggestion that does not compile, or does not fix the symptom.
        "apply each suggestion in a worktree",
        "post it as prose",
        # Siblings that merge cleanly as text and then fail to build.
        "trial-merge it with the open merge requests",
        # Agent-rule and doc files are claims about code.
        "a grep at the target tip",
        # A reasoned revert reported as a run one.
        "label each check static or run",
        # The script statuses, and what to do with each.
        "exit 4",
        "exit 5",
        # Posted is not the same as still there.
        "`appliable`",
        "re-read each thread before reporting it posted",
    ],
)
def test_pre_post_checks_carry_the_clause(clause: str) -> None:
    assert clause in _text(PRE_POST)


@pytest.mark.parametrize(
    "clause",
    [
        "anchor by content",
        "an empty fence deletes",
    ],
)
def test_gitlab_suggestion_mechanics(clause: str) -> None:
    assert clause in _text(SUGGESTIONS)


class TestAddressingSuggestionsIsWired:
    @pytest.mark.parametrize("step", ["2-triage.md", "4-fix.md"])
    def test_the_step_points_at_it(self, step: str) -> None:
        assert "addressing-suggestions.md" in _text(FIX_PR / "steps" / step)


@pytest.mark.parametrize(
    "clause",
    [
        # Two suggestions for one defect.
        "resolve the other with a pointer",
        # A merged MR has no branch to push to.
        "follow-up branch from the target",
        # The UI commits a suggestion with no test.
        "a test that fails without it",
        # Guard decisions, with the tie-breaker.
        "removing a guess wins over adding a branch",
        "a value read from another process, runtime or library is a boundary",
        # A "this is redundant" finding is a claim about the tests.
        "delete the code and run the tests",
        # Flake vs regression.
        "one green rerun is not evidence",
        # A moved stack head.
        "fast-forward only",
        # Someone else already fixed it.
        "drop yours",
    ],
)
def test_addressing_suggestions_carries_the_clause(clause: str) -> None:
    assert clause in _text(ADDRESSING)


PHASES = PLUGIN_ROOT / "command-modules/pr-review/modules/review-workflow-phases-1-4.md"


@pytest.mark.parametrize("clause", ["exit 4", "exit 5", "`--overlap post`"])
def test_the_workflow_step_that_runs_the_poster_names_its_refusals(
    clause: str,
) -> None:
    assert clause in _text(PHASES)
