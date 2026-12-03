"""Review checks for what reviewers caught on agent-written changes.

Reviewers on a set of agent-authored merge requests found tests that
passed on the old code, comments outside the diff that still described
removed behavior, and doc comments that narrated history. Self-review had
passed all of them. These tests hold the checks that catch each class,
and the comment shape findings are posted in.

The shape follows the one measured predictor of resolution: an inline
code suggestion. Long agent review comments are resolved less often
(arXiv 2607.21997, 54,791 comments).

Nothing imports these documents. A deleted passage would fail
silently. Each test anchors on a clause unique to the passage it guards.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = PLUGIN_ROOT.parents[1]
PR_REVIEW = PLUGIN_ROOT / "skills" / "pr-review-playbook"
MODULES = PR_REVIEW / "modules"
VALIDATE_PR = PLUGIN_ROOT / "skills" / "validate-pr-playbook" / "SKILL.md"
PR_PREP = PLUGIN_ROOT / "skills" / "pr-prep" / "SKILL.md"
PHASES_1_4 = (
    PLUGIN_ROOT
    / "command-modules"
    / "pr-review"
    / "modules"
    / "review-workflow-phases-1-4.md"
)


def _text(path: Path) -> str:
    """Collapse whitespace: an 80-column reflow must not break an anchor."""
    return re.sub(r"\s+", " ", path.read_text(encoding="utf-8"))


class TestTestsThatCannotFail:
    """A new test that passes on the base proves nothing about the change."""

    def test_pr_review_runs_new_tests_against_the_merge_base(self) -> None:
        assert "run each new or changed test against the merge base" in _text(
            PR_REVIEW / "SKILL.md"
        )

    def test_a_pass_on_the_base_is_a_finding_with_its_output(self) -> None:
        text = _text(PR_REVIEW / "SKILL.md")
        assert "passes on the base is an IN-SCOPE finding" in text

    def test_a_hunk_no_test_guards_is_found_by_reverting_it(self) -> None:
        """A test of new code errors on the base and passes pass 1 anyway."""
        assert "Pass 2: revert each behavior-changing hunk" in _text(VALIDATE_PR)
        assert "a hunk whose revert leaves every test green" in _text(
            PR_REVIEW / "SKILL.md"
        )

    def test_validate_pr_checks_every_new_test_not_one(self) -> None:
        assert "every new or changed test, not one representative" in _text(VALIDATE_PR)


class TestClaimsOutsideTheDiff:
    """A comment the diff did not touch can still be made false by it."""

    def test_q4_searches_outside_the_diff_for_changed_names(self) -> None:
        text = _text(MODULES / "review-questions.md")
        assert "outside the diff that still states the old behavior" in text

    def test_the_finding_goes_in_the_summary(self) -> None:
        text = _text(MODULES / "review-questions.md")
        assert "Post it in the summary review with both locations" in text


class TestTheFindingComment:
    """An inline comment states the fact, the trigger, then a fix or a choice."""

    @pytest.mark.parametrize(
        "clause",
        [
            "The first sentence states the defect as a fact about the code",
            "The second gives the sequence or the case that triggers it",
            "one closed question that names the options",
            "Repeats of one pattern go in one comment",
        ],
    )
    def test_suggestion_comments_define_the_shape(self, clause: str) -> None:
        assert clause in _text(MODULES / "suggestion-comments.md")

    def test_educational_paragraphs_stay_off_the_pull_request(self) -> None:
        # They left the inline comment first. Since the pull request bar
        # (modules/pr-bar.md) they leave the posted summary too.
        text = _text(PR_REVIEW / "SKILL.md")
        assert (
            "They stay in the local report and are not posted on the pull request."
            in text
        )

    def test_the_posting_example_follows_the_shape(self) -> None:
        """The example a session copies must not teach the old shape."""
        assert "Severity: BLOCKING" not in _text(PHASES_1_4)


class TestCodeCommentChecks:
    """Doc comments state the contract and the current behavior."""

    @pytest.mark.parametrize(
        "heading", ["### Narrates History", "### Narrates Every Branch"]
    )
    def test_comment_guidelines_name_both_patterns(self, heading: str) -> None:
        assert heading in (MODULES / "comment-guidelines.md").read_text(
            encoding="utf-8"
        )

    def test_slop_detection_audits_changed_source_comments(self) -> None:
        text = _text(MODULES / "slop-detection.md")
        assert "Audit the comments in changed source files" in text


class TestAuthorSideGates:
    """The author runs the same checks before the reviewer sees the change."""

    def test_pr_prep_runs_the_change_lenses(self) -> None:
        text = _text(PR_PREP)
        assert "change lenses in `Skill(pensive:bug-review-playbook)`" in text
        assert "outside the diff" in text
