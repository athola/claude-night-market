"""Contract tests for the pull request bar in /pr-review.

Feature: /pr-review holds every change to one bar.

As a reviewer reading a pull request
I want the review to admit only reachable findings, name the one job,
the ask, the existing and updated behavior, and the test that shows it
So that the posted review is short and every line in it is worth reading.

The bar was adapted from a Cursor skill kept in another engineer's home
directory. It named a writing skill and a red-team skill that do not
exist here, so the adaptation inlines the writing rules and names this
repository's red-team skill. Two choices were made by the maintainer:
the posted summary takes the bar's shape while the teaching paragraphs
stay in the local report, and a repository's own description template
wins over the bar's template.

Each test anchors on a clause that only the passage it guards contains,
so deleting that passage turns the test red. Line wraps are collapsed
first, so rewrapping prose does not.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
REPO_ROOT = PLUGIN_ROOT.parents[1]
SKILL_DIR = PLUGIN_ROOT / "skills" / "pr-review-playbook"
SKILL = SKILL_DIR / "SKILL.md"
MODULES = SKILL_DIR / "modules"
BAR = MODULES / "pr-bar.md"
COMMAND_MODULES = PLUGIN_ROOT / "command-modules" / "pr-review" / "modules"
PHASE_1 = COMMAND_MODULES / "review-workflow-phase-1.md"
PHASES_2_4 = COMMAND_MODULES / "review-workflow-phases-2-4.md"
PHASE_6 = COMMAND_MODULES / "review-workflow-phase-6.md"
RED_TEAM = REPO_ROOT / "plugins" / "pensive" / "skills" / "red-team-review-playbook"

CLOSING_LINES = ("Split:", "Ask:", "Test:")


def _flat(path: Path) -> str:
    """Read a file with line wraps collapsed to single spaces."""
    return " ".join(path.read_text(encoding="utf-8").split())


def _section(text: str, start: str, end: str) -> str:
    """Return the text between two markers, failing when either is absent."""
    assert start in text, f"missing marker: {start}"
    tail = text.split(start, 1)[1]
    assert end in tail, f"missing marker after {start}: {end}"
    return tail.split(end, 1)[0]


@pytest.fixture(scope="module")
def bar() -> str:
    assert BAR.exists(), f"missing module: {BAR}"
    return _flat(BAR)


@pytest.fixture(scope="module")
def posted() -> str:
    """The summary body Step 11 posts on the pull request."""
    text = PHASES_2_4.read_text(encoding="utf-8")
    return _section(text, "11. **Submit Review with Summary**", "**Review Event")


@pytest.fixture(scope="module")
def report() -> str:
    """The Phase 6 report template, which is the local report."""
    text = SKILL.read_text(encoding="utf-8")
    return _section(text, "### Phase 6: Generate Report", "### Local Output")


@pytest.mark.unit
class TestBarModuleIsWiredIn:
    """The skill loads the bar, and the bar says where it wins."""

    def test_bar_module_is_registered_in_skill_frontmatter(self) -> None:
        frontmatter = SKILL.read_text(encoding="utf-8").split("---")[1]
        assert "- modules/pr-bar.md" in frontmatter

    def test_bar_decides_findings_split_and_report_shape(self, bar: str) -> None:
        assert (
            "This module is the authority on what counts as a finding, whether to "
            "split, and the shape of the report." in bar
        )

    def test_red_team_skill_named_by_the_bar_exists(self, bar: str) -> None:
        assert "Skill(pensive:red-team-review-playbook)" in bar
        assert (RED_TEAM / "SKILL.md").exists()

    def test_bar_carries_one_section_per_rule(self, bar: str) -> None:
        for heading in (
            "## One Job",
            "## Tests",
            "## Realistic Cases",
            "## Behavior",
            "## Scope",
            "## The Ask",
            "## Writing",
            "## The Review",
            "## The Description",
        ):
            assert heading in bar, heading


@pytest.mark.unit
class TestBarIsSelfContained:
    """The source named files and skills this repository does not have."""

    @pytest.mark.parametrize("absent", ["plain-human", "red-team-pr", "RULES.md"])
    def test_bar_names_no_skill_or_file_from_the_source(
        self, bar: str, absent: str
    ) -> None:
        assert absent not in bar

    def test_bar_names_no_home_directory(self, bar: str) -> None:
        assert not re.search(r"/Users/|~/\.cursor|\.cursor/skills", bar)

    def test_bar_has_no_em_dash(self, bar: str) -> None:
        assert "—" not in bar


@pytest.mark.unit
class TestRules:
    """Each rule keeps the clause that makes it checkable."""

    def test_one_job_stacks_only_on_dependency(self, bar: str) -> None:
        assert "Stack a later request only when it needs the earlier one" in bar

    def test_split_is_never_blocking(self, bar: str) -> None:
        assert "A split is never BLOCKING." in bar

    def test_existing_test_counts_when_the_change_makes_it_pass(self, bar: str) -> None:
        assert (
            "An existing test counts when the change is what makes that test pass."
            in bar
        )

    def test_test_passing_on_old_code_does_not_count(self, bar: str) -> None:
        assert "A test that would pass on the old code does not count." in bar

    def test_refactor_is_exempt_from_fail_on_old(self, bar: str) -> None:
        assert "A refactor changes no behavior" in bar

    def test_unreachable_case_is_left_out(self, bar: str) -> None:
        assert (
            "A crashed process, a broken database, or a setup nobody runs "
            "does not." in bar
        )

    def test_reachability_does_not_lower_severity(self, bar: str) -> None:
        assert "A reachable case stays in at every severity." in bar

    def test_behavior_uses_the_same_words(self, bar: str) -> None:
        assert "Use the same words for the same things in both sentences." in bar

    def test_ask_names_the_step(self, bar: str) -> None:
        assert "Say which step of that work this request is." in bar

    def test_issue_reference_is_platform_neutral(self, bar: str) -> None:
        assert "which GitHub and GitLab both read as an issue" in bar
        assert "Reference a GitLab issue" not in bar

    def test_review_note_says_the_rule_then_stops(self, bar: str) -> None:
        assert "A review note says the rule, then stops." in bar


@pytest.mark.unit
class TestScopeAndHygieneModules:
    """The rules reach the modules that classify findings."""

    def test_scope_classification_routes_unreachable_cases_to_ignore(
        self,
    ) -> None:
        text = _flat(MODULES / "scope-classification.md")
        admission = _section(text, "## Admission", "| Category |")
        assert "IGNORE" in admission
        assert "pr-bar.md" in admission

    def test_hygiene_split_stacks_only_on_dependency(self) -> None:
        text = _flat(MODULES / "pr-hygiene.md")
        principle = _section(text, "## Principle 2", "## Principle 3")
        assert "only when it needs the earlier one" in principle
        assert "`Split:` line" in principle


@pytest.mark.unit
class TestPostedReview:
    """The summary posted on the pull request takes the bar's shape."""

    def test_posted_summary_states_existing_and_updated(self, posted: str) -> None:
        assert re.search(r"^\s*Existing: ", posted, re.M)
        assert re.search(r"^\s*Updated: ", posted, re.M)

    def test_posted_summary_ends_with_split_ask_test(self, posted: str) -> None:
        tail = [line.strip() for line in posted.splitlines() if line.strip()]
        closing = [line for line in tail if line.startswith(CLOSING_LINES)]
        assert [line.split(":")[0] for line in closing] == ["Split", "Ask", "Test"]

    def test_posted_summary_carries_no_teaching_paragraphs(self, posted: str) -> None:
        for field in ("Teachable Moment", "**Why**", "**Proof**"):
            assert field not in posted

    def test_posted_summary_keeps_the_verification_heading(self, posted: str) -> None:
        # The command's verification checklist greps for "PR Review".
        assert "## PR Review Summary" in posted


@pytest.mark.unit
class TestLocalReport:
    """The local report keeps the teaching and gains the bar's lines."""

    def test_report_opens_with_change_existing_updated(self, report: str) -> None:
        change = _section(report, "### Change", "### Review Questions")
        assert "Existing: " in change
        assert "Updated: " in change

    def test_closing_lines_sit_before_recommendation(self, report: str) -> None:
        closing = _section(report, "### Split, Ask, Test", "### Recommendation")
        for label in CLOSING_LINES:
            assert label in closing

    def test_teaching_stays_in_the_local_report_only(self) -> None:
        text = _flat(SKILL)
        assert (
            "They stay in the local report and are not posted on the pull request."
            in text
        )

    def test_local_mode_layout_carries_the_bar_lines(self) -> None:
        text = PHASES_2_4.read_text(encoding="utf-8")
        local = _section(text, "#### Local Output Mode", "#### Concise Mode")
        assert "## Change" in local
        assert "## Split, Ask, Test" in local


@pytest.mark.unit
class TestDescription:
    """A repository's own template wins over the bar's template."""

    def test_empty_description_checks_for_a_repo_template_first(self) -> None:
        text = _flat(PHASE_6)
        handling = _section(text, "**Empty Description Handling:**", "**Existing")
        assert "PULL_REQUEST_TEMPLATE" in handling
        assert "merge_request_templates" in handling
        assert "pr-bar.md" in handling

    def test_bar_template_has_its_headings_in_order(self, bar: str) -> None:
        template = _section(bar, "## The Description", "## Why These Rules")
        headings = [
            "## Overview",
            "## Behavior (Current)",
            "## Behavior (Desired)",
            "## Terms",
            "## Changes",
            "## How It Works (vs. Previous)",
            "## Tests",
        ]
        positions = [template.index(h) for h in headings]
        assert positions == sorted(positions)

    def test_repo_template_wins(self, bar: str) -> None:
        assert "The repository's own template comes first." in bar

    def test_description_gap_is_a_finding(self, bar: str) -> None:
        assert "Each one missing is an IN-SCOPE finding." in bar


@pytest.mark.unit
def test_exit_criteria_check_the_bar_lines() -> None:
    text = _flat(SKILL)
    criteria = _section(text, "## Exit Criteria", "## Supporting Modules")
    assert "`Existing:`" in criteria
    assert "`Split:`, `Ask:`, and `Test:`" in criteria


@pytest.mark.unit
class TestBarReachesEveryPostingPath:
    """Each path that posts or stores the review carries the bar."""

    def test_formal_review_summary_file_takes_the_bar_shape(self) -> None:
        text = _flat(PHASES_2_4)
        step = _section(text, "10. **Post One Formal Review", "10a. **Fallback")
        assert "posts that file as the review body unchanged" in step
        assert "pr-bar.md" in step

    def test_skill_phase_1_checks_the_description_before_posting(self) -> None:
        text = _flat(SKILL)
        phase = _section(text, "### Phase 1: Establish Scope Baseline", "### Phase 2")
        assert "before any review posts" in phase
        assert "Each one missing is an IN-SCOPE finding" in phase

    def test_command_phase_1_checks_the_description_before_posting(self) -> None:
        text = _flat(PHASE_1)
        phase = _section(text, "### Phase 1: Scope Establishment", "### Phase 1.5")
        assert "before any review posts" in phase
        assert "pr-bar.md" in phase

    def test_report_file_survives_a_missing_insights_script(self) -> None:
        text = _flat(PLUGIN_ROOT / "commands" / "pr-review.md")
        step = _section(text, "### Discussion Insights (Step 10)", "### PR Description")
        assert "Write it whether or not the insights script is present" in step
        assert "skip this step and say so" not in step
