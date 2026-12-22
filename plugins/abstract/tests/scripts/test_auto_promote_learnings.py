"""Tests for auto_promote_learnings.py.

Tests the severity-based auto-promotion that replaces reaction voting
for single-developer use. Verifies:
1. LEARNINGS.md parsing and priority scoring
2. Issue creation for high-severity items (>5.0)
3. Discussion posting for medium-severity items (2.0-5.0)
4. Deduplication via promoted_issues.json
5. Graceful failure handling
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

# Add scripts to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

import auto_promote_learnings
import post_learnings_to_discussions

# ---------------------------------------------------------------------------
# Sample data
# ---------------------------------------------------------------------------

SAMPLE_LEARNINGS_MD = """\
# Skill Performance Learnings

**Last Updated**: 2026-02-23 04:30:00 UTC
**Analysis Period**: Last 30 days
**Skills Analyzed**: 15
**Total Executions**: 342

---

## High-Impact Issues

Skills with significant problems requiring immediate attention.

### imbue:proof-of-work
**Type**: high_failure_rate
**Severity**: high
**Metric**: 42.3% success rate
**Detail**: 11/26 failures

### abstract:skill-auditor
**Type**: low_rating
**Severity**: medium
**Metric**: 2.8/5.0 rating
**Detail**: User evaluations indicate poor effectiveness

---

## Slow Execution

Skills exceeding 10s average execution time.

| Skill | Avg Duration | Max Duration | Executions |
|-------|--------------|--------------|------------|
| `sanctum:pr-agent` | 45.2s | 120.0s | 18 |

---

## Low User Ratings

Skills with < 3.5/5.0 average rating from evaluations.

### abstract:skill-auditor - 2.8/5.0
**Common Friction**:
- Too verbose output
- Slow execution

---

## Skill Performance Summary

| Skill | Executions | Success Rate | Avg Duration | Rating |
|-------|------------|--------------|--------------|--------|
| `imbue:proof-of-work` | 26 | 42.3% | 5.2s | 3.0/5.0 |
| `sanctum:pr-agent` | 18 | 88.9% | 45.2s | 4.2/5.0 |
| `abstract:skill-auditor` | 12 | 91.7% | 8.1s | 2.8/5.0 |
| `conserve:bloat-scan` | 8 | 100.0% | 3.4s | 4.5/5.0 |
"""


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def promote_module(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Import auto_promote_learnings with paths redirected."""
    importlib.reload(auto_promote_learnings)

    monkeypatch.setattr(
        auto_promote_learnings,
        "get_learnings_path",
        lambda: tmp_path / "LEARNINGS.md",
    )
    monkeypatch.setattr(
        auto_promote_learnings,
        "get_promoted_record_path",
        lambda: tmp_path / "promoted_issues.json",
    )
    return auto_promote_learnings


@pytest.fixture()
def learnings_file(tmp_path: Path) -> Path:
    """Create a sample LEARNINGS.md file."""
    path = tmp_path / "LEARNINGS.md"
    path.write_text(SAMPLE_LEARNINGS_MD)
    return path


# ---------------------------------------------------------------------------
# Priority scoring tests
# ---------------------------------------------------------------------------


class TestPriorityScoring:
    """Test the (Frequency × Impact) / Ease priority formula."""

    def test_high_failure_rate_scores_high(self, promote_module) -> None:
        """Given: A skill with high failure rate and many executions
        When: calculate_priority() is called
        Then: Score should be > 5.0 (auto-promote threshold)
        """
        item = {
            "skill": "imbue:proof-of-work",
            "type": "high_failure_rate",
            "severity": "high",
            "executions": 26,
            "success_rate": 42.3,
        }
        score = promote_module.calculate_priority(item)
        assert score > 5.0, f"Expected >5.0, got {score}"

    def test_low_rating_with_few_executions_scores_medium(self, promote_module) -> None:
        """Given: A skill with low rating and very few executions
        When: calculate_priority() is called
        Then: Score should be between 2.0 and 5.0 (discuss threshold)
        """
        item = {
            "skill": "abstract:skill-auditor",
            "type": "low_rating",
            "severity": "medium",
            "executions": 3,
            "avg_rating": 3.2,
        }
        score = promote_module.calculate_priority(item)
        assert 2.0 <= score <= 5.0, f"Expected 2.0-5.0, got {score}"

    def test_healthy_skill_scores_low(self, promote_module) -> None:
        """Given: A skill with good metrics
        When: calculate_priority() is called
        Then: Score should be < 2.0 (skip threshold)
        """
        item = {
            "skill": "conserve:bloat-scan",
            "type": "none",
            "severity": "low",
            "executions": 8,
            "success_rate": 100.0,
            "avg_rating": 4.5,
        }
        score = promote_module.calculate_priority(item)
        assert score < 2.0, f"Expected <2.0, got {score}"

    def test_slow_execution_scores_correctly(self, promote_module) -> None:
        """Given: A skill with slow execution
        When: calculate_priority() is called
        Then: Score reflects execution time severity
        """
        item = {
            "skill": "sanctum:pr-agent",
            "type": "slow_execution",
            "severity": "medium",
            "executions": 18,
            "avg_duration_ms": 45200,
        }
        score = promote_module.calculate_priority(item)
        assert score > 0, f"Expected positive score, got {score}"


# ---------------------------------------------------------------------------
# LEARNINGS.md parsing tests
# ---------------------------------------------------------------------------


class TestLearningsParsing:
    """Test parsing LEARNINGS.md into promotable items."""

    def test_extracts_high_impact_issues(
        self, promote_module, learnings_file: Path
    ) -> None:
        """Given: LEARNINGS.md with high-impact issues
        When: parse_improvement_items() is called
        Then: Returns items with correct skill names and types
        """
        items = promote_module.parse_improvement_items(learnings_file.read_text())
        skills = [i["skill"] for i in items]
        assert "imbue:proof-of-work" in skills

    def test_extracts_slow_skills(self, promote_module, learnings_file: Path) -> None:
        """Given: LEARNINGS.md with slow execution section
        When: parse_improvement_items() is called
        Then: Includes slow skills in results
        """
        items = promote_module.parse_improvement_items(learnings_file.read_text())
        slow_items = [i for i in items if i.get("type") == "slow_execution"]
        assert len(slow_items) > 0

    def test_extracts_low_rated_skills(
        self, promote_module, learnings_file: Path
    ) -> None:
        """Given: LEARNINGS.md with low-rated skills
        When: parse_improvement_items() is called
        Then: Includes low-rated skills in results
        """
        items = promote_module.parse_improvement_items(learnings_file.read_text())
        low_rated = [i for i in items if i.get("type") == "low_rating"]
        assert len(low_rated) > 0

    def test_returns_empty_for_missing_file(self, promote_module) -> None:
        """Given: No LEARNINGS.md content
        When: parse_improvement_items() is called with empty string
        Then: Returns empty list
        """
        items = promote_module.parse_improvement_items("")
        assert items == []


# ---------------------------------------------------------------------------
# Deduplication tests
# ---------------------------------------------------------------------------


class TestDeduplication:
    """Test that items aren't promoted twice."""

    def test_skips_already_promoted_items(self, promote_module, tmp_path: Path) -> None:
        """Given: An item was previously promoted (in promoted_issues.json)
        When: should_promote() is called for that item
        Then: Returns False
        """
        record_path = tmp_path / "promoted_issues.json"
        record_path.write_text(
            json.dumps(
                {
                    "promoted": {
                        "imbue:proof-of-work:high_failure_rate": "https://github.com/athola/claude-night-market/issues/999"
                    }
                }
            )
        )

        record = promote_module.PromotedIssueRecord.load(record_path)
        assert record.is_promoted("imbue:proof-of-work:high_failure_rate")

    def test_allows_new_items(self, promote_module, tmp_path: Path) -> None:
        """Given: An item has never been promoted
        When: should_promote() is called
        Then: Returns True
        """
        record_path = tmp_path / "promoted_issues.json"
        record = promote_module.PromotedIssueRecord.load(record_path)
        assert not record.is_promoted("new:skill:issue_type")

    def test_record_persists_to_disk(self, promote_module, tmp_path: Path) -> None:
        """Given: A promotion is recorded
        When: Record is saved and reloaded
        Then: The promotion is still tracked
        """
        record_path = tmp_path / "promoted_issues.json"
        record = promote_module.PromotedIssueRecord.load(record_path)
        record.add("test:skill:type", "https://example.com/issue/1")
        record.save(record_path)

        reloaded = promote_module.PromotedIssueRecord.load(record_path)
        assert reloaded.is_promoted("test:skill:type")


# ---------------------------------------------------------------------------
# Issue creation tests
# ---------------------------------------------------------------------------


class TestIssueCreation:
    """Test GitHub issue creation for high-severity items."""

    def test_creates_issue_for_high_priority_item(
        self, promote_module, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: An item with priority > 5.0
        When: promote_to_issue() is called
        Then: gh CLI is invoked to create an issue
        """
        mock_run = MagicMock(
            return_value=MagicMock(
                returncode=0,
                stdout="https://github.com/athola/claude-night-market/issues/100\n",
            )
        )
        monkeypatch.setattr("subprocess.run", mock_run)

        item = {
            "skill": "imbue:proof-of-work",
            "type": "high_failure_rate",
            "metric": "42.3% success rate",
            "detail": "11/26 failures",
        }
        url = promote_module.promote_to_issue(item, "athola/claude-night-market")
        assert url is not None
        mock_run.assert_called_once()

        # Verify the gh command structure
        cmd = mock_run.call_args[0][0]
        assert "gh" in cmd[0]
        assert "issue" in cmd
        assert "create" in cmd

    def test_issue_has_correct_label(
        self, promote_module, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: An item being promoted to issue
        When: promote_to_issue() is called
        Then: Issue has improvement:auto-promoted label
        """
        mock_run = MagicMock(
            return_value=MagicMock(
                returncode=0,
                stdout="https://github.com/test/issues/1\n",
            )
        )
        monkeypatch.setattr("subprocess.run", mock_run)

        item = {
            "skill": "test:skill",
            "type": "high_failure_rate",
            "metric": "50% success rate",
            "detail": "details",
        }
        promote_module.promote_to_issue(item, "test/repo")

        cmd = mock_run.call_args[0][0]
        cmd_str = " ".join(cmd)
        assert "improvement:auto-promoted" in cmd_str


# ---------------------------------------------------------------------------
# Discussion posting tests (medium severity)
# ---------------------------------------------------------------------------


class TestDiscussionPosting:
    """Test Discussion posting for medium-severity items."""

    @staticmethod
    def _fake_gh(created: list[dict], *, category: str | None = "DIC_learn"):
        """Answer the three GraphQL calls a discussion post makes."""
        nodes = [{"id": category, "slug": "learnings"}] if category else []

        def fake(query: str, variables: dict | None = None) -> dict:
            if "discussionCategories" in query:
                return {
                    "data": {"repository": {"discussionCategories": {"nodes": nodes}}}
                }
            if "createDiscussion" in query:
                created.append(variables or {})
                url = "https://github.com/test/discussions/1"
                return {"data": {"createDiscussion": {"discussion": {"url": url}}}}
            return {"data": {"repository": {"id": "R_1"}}}

        return fake

    @pytest.fixture
    def discussions_module(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        """post_learnings_to_discussions with its config dir in tmp_path."""
        monkeypatch.setattr(
            post_learnings_to_discussions, "get_config_dir", lambda: tmp_path
        )
        return post_learnings_to_discussions

    def test_posts_discussion_for_medium_priority_item(
        self, promote_module, discussions_module, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: An item with priority between 2.0 and 5.0
        When: post_to_discussion() is called
        Then: A discussion titled for the skill is created in "learnings"
        """
        created: list[dict] = []
        monkeypatch.setattr(discussions_module, "_gh_graphql", self._fake_gh(created))

        item = {
            "skill": "abstract:skill-auditor",
            "type": "low_rating",
            "metric": "2.8/5.0 rating",
            "detail": "User evaluations indicate poor effectiveness",
        }
        url = promote_module.post_to_discussion(item, "athola", "cnm")

        assert url == "https://github.com/test/discussions/1"
        assert len(created) == 1
        assert created[0]["categoryId"] == "DIC_learn"
        assert created[0]["title"] == "[Improvement] abstract:skill-auditor: low_rating"
        assert "2.8/5.0 rating" in created[0]["body"]

    def test_no_learnings_category_posts_nothing(
        self, promote_module, discussions_module, monkeypatch, capsys
    ) -> None:
        """A repo without a "learnings" category is skipped with a note."""
        created: list[dict] = []
        monkeypatch.setattr(
            discussions_module, "_gh_graphql", self._fake_gh(created, category=None)
        )
        item = {"skill": "a:b", "type": "low_rating"}

        assert promote_module.post_to_discussion(item, "o", "r") is None
        assert created == []
        assert 'No "learnings" category on o/r' in capsys.readouterr().err

    def test_gh_failure_while_posting_returns_none(
        self, promote_module, discussions_module, monkeypatch, capsys
    ) -> None:
        """A gh failure after the category lookup is warned about, not raised."""

        def failing(query: str, variables: dict | None = None) -> dict:
            if "discussionCategories" in query:
                return self._fake_gh([])(query, variables)
            raise discussions_module._GhError("HTTP 502", cmd=["gh"])

        monkeypatch.setattr(discussions_module, "_gh_graphql", failing)
        item = {"skill": "a:b", "type": "low_rating"}

        assert promote_module.post_to_discussion(item, "o", "r") is None
        assert "Discussion posting failed: HTTP 502" in capsys.readouterr().err


class TestHasExistingIssue:
    """The duplicate check reads gh issue list output.

    A check that could not run returns None, never False: False means "no
    duplicate" and lets the caller file an issue that may already exist.
    """

    @pytest.mark.parametrize(
        ("returncode", "stdout", "expected"),
        [
            (0, '[{"number": 12}]', True),
            (0, "[]", False),
            (0, "", False),
            (1, "", None),
            (0, "<html>rate limited</html>", None),
        ],
        ids=["match", "no-match", "empty-output", "gh-nonzero", "non-json-output"],
    )
    def test_reads_gh_issue_list_result(
        self, promote_module, monkeypatch, returncode, stdout, expected
    ) -> None:
        run = MagicMock(
            return_value=MagicMock(returncode=returncode, stdout=stdout, stderr="")
        )
        monkeypatch.setattr("subprocess.run", run)
        item = {"skill": "a:b", "type": "high_failure_rate"}

        assert promote_module.has_existing_issue(item, "o/r") is expected
        cmd = run.call_args[0][0]
        assert cmd[cmd.index("--search") + 1].startswith(
            "[Auto-Improvement] a:b: high_failure_rate"
        )

    @pytest.mark.parametrize(
        "error",
        [
            FileNotFoundError("gh"),
            subprocess.TimeoutExpired(cmd="gh", timeout=15),
        ],
        ids=["gh-missing", "gh-timeout"],
    )
    def test_unrunnable_gh_reads_as_unknown_with_a_warning(
        self, promote_module, monkeypatch, capsys, error
    ) -> None:
        monkeypatch.setattr("subprocess.run", MagicMock(side_effect=error))
        item = {"skill": "a:b", "type": "t"}

        assert promote_module.has_existing_issue(item, "o/r") is None
        assert "duplicate check" in capsys.readouterr().err

    def test_run_auto_promote_skips_duplicate_check_below_threshold(
        self, promote_module, tmp_path: Path, monkeypatch
    ) -> None:
        """A gh call per sub-threshold item spent the Stop hook's budget (ABS-1)."""
        (tmp_path / "LEARNINGS.md").write_text("x")
        item = {"skill": "p:s", "type": "t", "metric": "m", "detail": "d"}
        monkeypatch.setattr(
            promote_module, "parse_improvement_items", lambda _c: [item]
        )
        monkeypatch.setattr(promote_module, "detect_target_repo", lambda: ("o", "n"))
        monkeypatch.setattr(promote_module, "calculate_priority", lambda _i: 0.0)
        duplicate = MagicMock(return_value=False)
        monkeypatch.setattr(promote_module, "has_existing_issue", duplicate)

        promote_module.run_auto_promote()

        duplicate.assert_not_called()

    def test_failed_duplicate_check_promotes_nothing_and_retries_later(
        self, promote_module, tmp_path: Path, monkeypatch, capsys
    ) -> None:
        """An unknown duplicate state skips the item without recording it."""
        (tmp_path / "LEARNINGS.md").write_text("x")
        item = {"skill": "p:s", "type": "t", "metric": "m", "detail": "d"}
        monkeypatch.setattr(
            promote_module, "parse_improvement_items", lambda _c: [item]
        )
        monkeypatch.setattr(promote_module, "detect_target_repo", lambda: ("o", "n"))
        monkeypatch.setattr(promote_module, "calculate_priority", lambda _i: 9.0)
        monkeypatch.setattr(
            "subprocess.run", MagicMock(return_value=MagicMock(returncode=1, stdout=""))
        )
        issue = MagicMock(return_value="https://example.invalid/issues/1")
        discussion = MagicMock(return_value="https://example.invalid/discussions/1")
        monkeypatch.setattr(promote_module, "promote_to_issue", issue)
        monkeypatch.setattr(promote_module, "post_to_discussion", discussion)

        assert promote_module.run_auto_promote() == []

        issue.assert_not_called()
        discussion.assert_not_called()
        record = promote_module.PromotedIssueRecord.load(
            tmp_path / "promoted_issues.json"
        )
        assert not record.is_promoted("p:s:t")
        assert "duplicate check failed for 'p:s:t'" in capsys.readouterr().err


class TestMain:
    """main reports what it promoted and never fails the hook."""

    def test_prints_promoted_urls(self, promote_module, monkeypatch, capsys) -> None:
        monkeypatch.setattr(promote_module, "run_auto_promote", lambda: ["u1", "u2"])
        promote_module.main()
        out = capsys.readouterr().out
        assert "Promoted 2 item(s):" in out
        assert "  u2" in out

    def test_reports_nothing_promoted(
        self, promote_module, monkeypatch, capsys
    ) -> None:
        monkeypatch.setattr(promote_module, "run_auto_promote", lambda: [])
        promote_module.main()
        assert "No items promoted." in capsys.readouterr().out

    def test_failure_exits_zero_with_a_warning(
        self, promote_module, monkeypatch, capsys
    ) -> None:
        def boom() -> list[str]:
            raise RuntimeError("boom")

        monkeypatch.setattr(promote_module, "run_auto_promote", boom)
        with pytest.raises(SystemExit) as exc:
            promote_module.main()
        assert exc.value.code == 0
        assert "Auto-promotion failed: boom" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Graceful failure tests
# ---------------------------------------------------------------------------


class TestGracefulFailure:
    """Test that failures don't crash the hook pipeline."""

    def test_returns_empty_when_learnings_missing(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given: LEARNINGS.md doesn't exist
        When: run_auto_promote() is called
        Then: Returns empty list (no crashes)
        """
        result = promote_module.run_auto_promote()
        assert result == []

    def test_handles_gh_cli_not_found(
        self, promote_module, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """Given: gh CLI is not installed
        When: promote_to_issue() is called
        Then: Returns None gracefully
        """
        monkeypatch.setattr(
            "subprocess.run",
            MagicMock(side_effect=FileNotFoundError("gh not found")),
        )

        item = {
            "skill": "test:skill",
            "type": "test",
            "metric": "test",
            "detail": "test",
        }
        result = promote_module.promote_to_issue(item, "test/repo")
        assert result is None

    def test_handles_malformed_learnings(self, promote_module, tmp_path: Path) -> None:
        """Given: LEARNINGS.md has invalid content
        When: parse_improvement_items() is called
        Then: Returns empty list
        """
        items = promote_module.parse_improvement_items("not valid markdown")
        assert items == []

    def test_returns_none_when_gh_returns_nonzero(
        self, promote_module, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: gh CLI returns a non-zero exit code
        When: promote_to_issue() is called
        Then: Returns None (not a URL)
        """
        monkeypatch.setattr(
            "subprocess.run",
            MagicMock(
                return_value=MagicMock(
                    returncode=1,
                    stderr="label not found",
                )
            ),
        )

        item = {
            "skill": "test:skill",
            "type": "test",
            "metric": "test",
            "detail": "test",
        }
        result = promote_module.promote_to_issue(item, "test/repo")
        assert result is None

    def test_handles_generic_exception_in_promote(
        self, promote_module, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: subprocess.run raises an unexpected exception
        When: promote_to_issue() is called
        Then: Returns None gracefully
        """
        monkeypatch.setattr(
            "subprocess.run",
            MagicMock(side_effect=OSError("unexpected")),
        )

        item = {
            "skill": "test:skill",
            "type": "test",
            "metric": "test",
            "detail": "test",
        }
        result = promote_module.promote_to_issue(item, "test/repo")
        assert result is None


# ---------------------------------------------------------------------------
# Additional priority scoring tests
# ---------------------------------------------------------------------------


class TestPriorityScoringEdgeCases:
    """Test edge cases in the priority formula."""

    def test_excessive_failures_type_has_high_fixed_impact(
        self, promote_module
    ) -> None:
        """Given: An item with type 'excessive_failures'
        When: calculate_priority() is called
        Then: Uses fixed high impact of 8.0
        """
        item = {
            "skill": "broken:skill",
            "type": "excessive_failures",
            "severity": "high",
            "executions": 10,
        }
        score = promote_module.calculate_priority(item)
        # (10 * 8.0) / 2.0 = 40.0
        assert score == pytest.approx(40.0)

    def test_unknown_type_has_minimal_impact(self, promote_module) -> None:
        """Given: An item with an unrecognized type
        When: calculate_priority() is called
        Then: Uses minimal impact (0.1)
        """
        item = {
            "skill": "some:skill",
            "type": "completely_unknown",
            "severity": "low",
            "executions": 5,
        }
        score = promote_module.calculate_priority(item)
        # (5 * 0.1) / 5.0 = 0.1
        assert score == pytest.approx(0.1)

    def test_zero_executions_treated_as_one(self, promote_module) -> None:
        """Given: An item with 0 executions
        When: calculate_priority() is called
        Then: Frequency is clamped to 1 (never zero)
        """
        item = {
            "skill": "new:skill",
            "type": "high_failure_rate",
            "severity": "high",
            "executions": 0,
            "success_rate": 0.0,
        }
        score = promote_module.calculate_priority(item)
        # frequency=1, impact=(100-0)/10=10, ease=2.0 -> 5.0
        assert score == pytest.approx(5.0)

    def test_unknown_severity_defaults_to_low_ease(self, promote_module) -> None:
        """Given: An item with an unrecognized severity
        When: calculate_priority() is called
        Then: Ease defaults to 5.0 (low)
        """
        item = {
            "skill": "test:skill",
            "type": "excessive_failures",
            "severity": "critical",  # Not in ease_map
            "executions": 1,
        }
        score = promote_module.calculate_priority(item)
        # (1 * 8.0) / 5.0 = 1.6
        assert score == pytest.approx(1.6)


# ---------------------------------------------------------------------------
# Deduplication record edge cases
# ---------------------------------------------------------------------------


class TestDeduplicationEdgeCases:
    """Test PromotedIssueRecord edge cases."""

    def test_load_with_corrupt_json(self, promote_module, tmp_path: Path) -> None:
        """Given: promoted_issues.json contains invalid JSON
        When: PromotedIssueRecord.load() is called
        Then: Returns empty record (does not crash)
        """
        record_path = tmp_path / "promoted_issues.json"
        record_path.write_text("{not valid json")

        record = promote_module.PromotedIssueRecord.load(record_path)
        assert record.promoted == {}

    def test_load_with_missing_promoted_key(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given: JSON file exists but lacks 'promoted' key
        When: PromotedIssueRecord.load() is called
        Then: Returns empty record
        """
        record_path = tmp_path / "promoted_issues.json"
        record_path.write_text(json.dumps({"other": "data"}))

        record = promote_module.PromotedIssueRecord.load(record_path)
        assert record.promoted == {}

    def test_save_creates_parent_directories(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given: Parent directory doesn't exist
        When: record.save() is called
        Then: Directories are created
        """
        record_path = tmp_path / "deep" / "nested" / "promoted_issues.json"
        record = promote_module.PromotedIssueRecord()
        record.add("test:key", "https://example.com")
        record.save(record_path)

        assert record_path.exists()
        reloaded = promote_module.PromotedIssueRecord.load(record_path)
        assert reloaded.is_promoted("test:key")


# ---------------------------------------------------------------------------
# Parsing edge cases
# ---------------------------------------------------------------------------


class TestParsingEdgeCases:
    """Test LEARNINGS.md parsing edge cases."""

    def test_deduplicates_skill_across_sections(self, promote_module) -> None:
        """Given: A skill appears in both High-Impact and Low-Rated sections
        When: parse_improvement_items() is called
        Then: Skill appears only once, with rating enriched
        """
        items = promote_module.parse_improvement_items(SAMPLE_LEARNINGS_MD)
        auditor_items = [i for i in items if i["skill"] == "abstract:skill-auditor"]
        # Should appear once from High-Impact, with rating enriched
        assert len(auditor_items) == 1
        assert auditor_items[0].get("avg_rating") == 2.8

    def test_enriches_items_with_summary_table_data(self, promote_module) -> None:
        """Given: LEARNINGS.md has a Summary table
        When: parse_improvement_items() extracts high-impact items
        Then: Items are enriched with executions from the summary table
        """
        items = promote_module.parse_improvement_items(SAMPLE_LEARNINGS_MD)
        pow_items = [i for i in items if i["skill"] == "imbue:proof-of-work"]
        assert len(pow_items) == 1
        assert pow_items[0]["executions"] == 26
        assert pow_items[0]["success_rate"] == 42.3

    def test_whitespace_only_content_returns_empty(self, promote_module) -> None:
        """Given: Content is only whitespace
        When: parse_improvement_items() is called
        Then: Returns empty list
        """
        items = promote_module.parse_improvement_items("   \n\n  ")
        assert items == []


# ---------------------------------------------------------------------------
# Full pipeline tests
# ---------------------------------------------------------------------------


class TestRunAutoPromotePipeline:
    """Test the full run_auto_promote() pipeline."""

    def test_promotes_high_priority_items(
        self, promote_module, learnings_file: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: LEARNINGS.md has items scoring above 5.0
        When: run_auto_promote() is called
        Then: Creates GitHub Issues for those items
        """
        mock_issue = MagicMock(return_value="https://github.com/test/issues/1")
        mock_discuss = MagicMock(return_value="https://github.com/test/discussions/1")
        monkeypatch.setattr(promote_module, "promote_to_issue", mock_issue)
        monkeypatch.setattr(promote_module, "post_to_discussion", mock_discuss)
        monkeypatch.setattr(
            promote_module,
            "detect_target_repo",
            MagicMock(return_value=("athola", "cnm")),
        )
        monkeypatch.setattr(
            promote_module,
            "has_existing_issue",
            MagicMock(return_value=False),
        )

        urls = promote_module.run_auto_promote()
        assert len(urls) > 0
        # At least one issue should have been promoted
        assert mock_issue.called or mock_discuss.called

    @pytest.mark.parametrize(
        ("promoted", "dup"), [(True, False), (False, True)], ids=["promoted", "dup"]
    )
    def test_an_item_already_filed_is_not_posted_again(
        self,
        promote_module,
        monkeypatch: pytest.MonkeyPatch,
        promoted: bool,
        dup: bool,
    ) -> None:
        """Given: An item this store promoted, or one GitHub already has
        When: _promote_item() is called on it
        Then: Neither poster runs, so no repeat issue is filed
        """
        issue = MagicMock(return_value="https://github.com/test/issues/2")
        discuss = MagicMock(return_value="https://github.com/test/discussions/2")
        monkeypatch.setattr(promote_module, "promote_to_issue", issue)
        monkeypatch.setattr(promote_module, "post_to_discussion", discuss)
        monkeypatch.setattr(
            promote_module, "has_existing_issue", MagicMock(return_value=dup)
        )
        item = max(
            promote_module.parse_improvement_items(SAMPLE_LEARNINGS_MD),
            key=promote_module.calculate_priority,
        )
        key = f"{item['skill']}:{item['type']}"
        record = promote_module.PromotedIssueRecord()
        if promoted:
            record.add(key, "https://example.com/already")

        url = promote_module._promote_item(item, record, "o/r", "o", "r")

        assert url is None
        issue.assert_not_called()
        discuss.assert_not_called()
        assert record.is_promoted(key)

    def test_returns_empty_for_empty_learnings(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given: LEARNINGS.md exists but is empty
        When: run_auto_promote() is called
        Then: Returns empty list
        """
        (tmp_path / "LEARNINGS.md").write_text("")
        urls = promote_module.run_auto_promote()
        assert urls == []


# ---------------------------------------------------------------------------
# CLI main() tests
# ---------------------------------------------------------------------------


class TestMainCLI:
    """Test the main() CLI entry point."""

    def test_main_prints_promoted_count(
        self, promote_module, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """Given: Items are promoted successfully
        When: main() is called
        Then: Prints count and URLs
        """
        monkeypatch.setattr(
            promote_module,
            "run_auto_promote",
            MagicMock(return_value=["https://github.com/test/issues/1"]),
        )

        promote_module.main()

        captured = capsys.readouterr()
        assert "Promoted 1 item(s)" in captured.out

    def test_main_prints_no_items_message(
        self, promote_module, monkeypatch: pytest.MonkeyPatch, capsys
    ) -> None:
        """Given: No items are promoted
        When: main() is called
        Then: Prints 'No items promoted.'
        """
        monkeypatch.setattr(
            promote_module,
            "run_auto_promote",
            MagicMock(return_value=[]),
        )

        promote_module.main()

        captured = capsys.readouterr()
        assert "No items promoted." in captured.out

    def test_main_handles_exception_gracefully(
        self, promote_module, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given: run_auto_promote() raises an exception
        When: main() is called
        Then: Prints warning and exits cleanly (exit code 0)
        """
        monkeypatch.setattr(
            promote_module,
            "run_auto_promote",
            MagicMock(side_effect=RuntimeError("unexpected")),
        )

        with pytest.raises(SystemExit) as exc_info:
            promote_module.main()

        assert exc_info.value.code == 0


class TestPromotionGate:
    """Verify-before-promote gate (verify-then-close learning).

    The Insight Engine should not mint a fresh issue for a finding
    whose referenced locations the codebase has already removed.
    """

    def _repo_with_skill(self, root: Path, plugin: str, name: str) -> None:
        skill_dir = root / "plugins" / plugin / "skills" / name
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("---\nname: x\n---\n")

    @pytest.mark.unit
    def test_skips_when_referenced_file_gone(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given a finding whose only referenced file no longer exists,
        When the gate verifies it,
        Then promotion is skipped (status missing, high confidence).

        Genuine skip path: a probed path that is absent. (A bare skill
        id that resolves to nothing is non-skipping. See below.)
        """
        item = {"skill": "", "detail": "plugins/leyline/skills/gone/SKILL.md"}
        verdict = promote_module.verify_item_locations(item, repo_root=tmp_path)
        assert verdict.status == "missing"
        assert verdict.confidence == "high"
        assert promote_module.should_skip_promotion(verdict)

    @pytest.mark.unit
    def test_does_not_skip_when_skill_id_unresolvable(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given a finding whose skill id maps to no on-disk location,
        When the gate verifies it,
        Then promotion is allowed (no_refs, not missing).

        Regression (S-b): an unresolvable ``plugin:name`` id must not
        masquerade as ``missing`` and silently skip a live finding: a
        renamed skill would otherwise be wrongly dropped.
        """
        item = {"skill": "leyline:renamed-skill", "type": "improvement"}
        verdict = promote_module.verify_item_locations(item, repo_root=tmp_path)
        assert verdict.status == "no_refs"
        assert not promote_module.should_skip_promotion(verdict)

    @pytest.mark.unit
    def test_promotes_when_skill_location_present(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given a finding whose skill still exists,
        When the gate verifies it,
        Then promotion is allowed (status present).
        """
        self._repo_with_skill(tmp_path, "leyline", "git-platform")
        item = {"skill": "leyline:git-platform", "type": "improvement"}
        verdict = promote_module.verify_item_locations(item, repo_root=tmp_path)
        assert verdict.status == "present"
        assert not promote_module.should_skip_promotion(verdict)

    @pytest.mark.unit
    def test_does_not_skip_when_unverifiable(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given an item with no resolvable location references,
        When the gate verifies it,
        Then promotion is allowed (no_refs never blocks).
        """
        item = {"skill": "bare-name-no-plugin", "type": "improvement"}
        verdict = promote_module.verify_item_locations(item, repo_root=tmp_path)
        assert verdict.status == "no_refs"
        assert not promote_module.should_skip_promotion(verdict)

    @pytest.mark.unit
    def test_uses_where_field_file_reference(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given an item whose detail cites a file that exists,
        When the gate verifies it,
        Then the location is found present.
        """
        (tmp_path / "CHANGELOG.md").write_text("a\nb\nc\n")
        item = {"skill": "", "detail": "CHANGELOG.md L2-3"}
        verdict = promote_module.verify_item_locations(item, repo_root=tmp_path)
        assert verdict.status == "present"

    # --- C2: repo-root validation (gate fails open on a bad root) ---

    @pytest.mark.unit
    def test_stale_skip_reason_disabled_on_invalid_root(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given a repo root that is not the night-market tree,
        When the gate runs,
        Then it is disabled (returns None) rather than skipping every
        finding because every probed path is 'missing'.

        Regression (C2): a wrong root must not silently skip 100% of
        findings. It disables the gate and promotes normally.
        """
        bad_root = tmp_path / "not-a-repo"
        bad_root.mkdir()
        item = {"skill": "", "detail": "plugins/leyline/skills/gone/SKILL.md"}
        assert promote_module.stale_skip_reason(item, repo_root=bad_root) is None

    @pytest.mark.unit
    def test_stale_skip_reason_active_on_valid_root(
        self, promote_module, tmp_path: Path
    ) -> None:
        """Given a valid repo root (has .git),
        When a finding's only referenced path is gone,
        Then the gate returns a skip rationale.
        """
        (tmp_path / ".git").mkdir()
        item = {"skill": "", "detail": "plugins/leyline/skills/gone/SKILL.md"}
        reason = promote_module.stale_skip_reason(item, repo_root=tmp_path)
        assert reason is not None
        assert "no longer exist" in reason
        assert "plugins/leyline/skills/gone/SKILL.md" in reason

    # --- C3: gate call fails open if verification raises ---

    @pytest.mark.unit
    def test_stale_skip_reason_fails_open_on_exception(
        self, promote_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given verify_item_locations raises (e.g. NUL byte in a path),
        When the gate runs,
        Then it returns None (promote) instead of propagating and
        dropping the rest of the batch.

        Regression (C3): one bad finding must not abort promotion.
        """
        (tmp_path / ".git").mkdir()

        def boom(*_a, **_k):
            raise ValueError("embedded null byte")

        monkeypatch.setattr(promote_module, "verify_item_locations", boom)
        item = {"skill": "imbue:proof-of-work", "type": "high_failure_rate"}
        assert promote_module.stale_skip_reason(item, repo_root=tmp_path) is None

    # --- C5: end-to-end gate skip-branch through run_auto_promote ---

    @pytest.mark.unit
    def test_run_auto_promote_skips_stale_promotes_live(
        self, promote_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Given a high-priority stale item and a high-priority live item,
        When run_auto_promote() executes,
        Then the stale item is NOT promoted (recorded stale-skipped and
        excluded from the URL list) while the live item IS promoted.

        Regression (C5): a defect that inverts the gate, reorders it, or
        drops the ``continue`` would pass every isolated test while
        silently promoting or dropping high-priority findings. This
        drives the real loop end-to-end.
        """
        (tmp_path / ".git").mkdir()
        (tmp_path / "LIVE.md").write_text("line\n")
        (tmp_path / "LEARNINGS.md").write_text("# placeholder\n")

        stale = {
            "skill": "leyline:gone",
            "type": "high_failure_rate",
            "severity": "high",
            "executions": 26,
            "success_rate": 42.3,
            "detail": "plugins/leyline/skills/gone/SKILL.md",
        }
        live = {
            "skill": "imbue:proof-of-work",
            "type": "high_failure_rate",
            "severity": "high",
            "executions": 26,
            "success_rate": 42.3,
            "detail": "LIVE.md",
        }
        assert promote_module.calculate_priority(stale) >= 5.0
        assert promote_module.calculate_priority(live) >= 5.0

        monkeypatch.setattr(
            promote_module, "parse_improvement_items", lambda _c: [stale, live]
        )
        monkeypatch.setattr(
            promote_module, "detect_target_repo", lambda: ("athola", "cnm")
        )
        monkeypatch.setattr(promote_module, "has_existing_issue", lambda *_a: False)
        monkeypatch.setattr(promote_module, "get_repo_root", lambda: tmp_path)
        promoted_items = []

        def fake_promote(item, _repo):
            promoted_items.append(item["skill"])
            return f"https://github.com/athola/cnm/issues/{len(promoted_items)}"

        monkeypatch.setattr(promote_module, "promote_to_issue", fake_promote)

        urls = promote_module.run_auto_promote()

        assert promoted_items == ["imbue:proof-of-work"], (
            f"stale finding was not skipped: promoted {promoted_items}"
        )
        assert len(urls) == 1
        record = promote_module.PromotedIssueRecord.load(
            tmp_path / "promoted_issues.json"
        )
        assert record.promoted["leyline:gone:high_failure_rate"] == "stale-skipped"


def test_a_score_of_exactly_the_threshold_goes_to_discussion(
    promote_module, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A score of exactly 5.0 is posted to Discussions, not an issue.

    The module documents "Score > 5.0 -> issue, <= 5.0 -> Discussions" and
    the issue body says the score "exceeded" 5.0; the gate used >=, so a
    5.0 item opened an issue claiming it exceeded 5.0.
    """
    (tmp_path / "LEARNINGS.md").write_text("x")
    item = {"skill": "p:s", "type": "t", "metric": "m", "detail": "d"}
    monkeypatch.setattr(promote_module, "parse_improvement_items", lambda _c: [item])
    monkeypatch.setattr(promote_module, "detect_target_repo", lambda: ("o", "n"))
    monkeypatch.setattr(promote_module, "calculate_priority", lambda _i: 5.0)
    monkeypatch.setattr(promote_module, "has_existing_issue", lambda *_a: False)
    issue = MagicMock(return_value="https://example.invalid/issues/1")
    discussion = MagicMock(return_value="https://example.invalid/discussions/1")
    monkeypatch.setattr(promote_module, "promote_to_issue", issue)
    monkeypatch.setattr(promote_module, "post_to_discussion", discussion)
    promote_module.run_auto_promote()
    issue.assert_not_called()
    discussion.assert_called_once()


def test_promoted_record_follows_a_relocated_config_dir(tmp_path, monkeypatch):
    """GIVEN CLAUDE_CONFIG_DIR set
    WHEN the promotion dedup record path is resolved
    THEN it sits beside posted.json under that dir, not under ~/.claude
    """
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))

    assert auto_promote_learnings.get_promoted_record_path() == (
        tmp_path / "skills" / "discussions" / "promoted_issues.json"
    )
