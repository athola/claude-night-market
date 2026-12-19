"""Tests for the SKILL.md Exit-Criteria coverage guard.

The guard counts SKILL.md files that lack an ``## Exit Criteria`` section
(required by ``.claude/rules/skill-exit-criteria.md``) and fails a commit
when that count rises above a committed baseline.

The issue #454 backfill it was built for is complete, so the baseline is
zero and the ratchet is now a hard gate: the first skill to ship without
the section fails. Two things had to be true for that to hold, and each
is asserted below. The count and the allowance have to move together, or
a cleared backlog leaves behind silent permission. And the guard has to
walk the surface the rule governs, or it judges reference documentation
by a standard written for shipped skills.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import check_skill_exit_criteria_drift as gate
from check_skill_exit_criteria_drift import evaluate_drift, has_exit_criteria


class TestHasExitCriteria:
    """Detection of the Exit-Criteria heading in SKILL.md text."""

    def test_detects_h2_heading(self) -> None:
        """A standard ``## Exit Criteria`` heading is detected."""
        text = "# Skill\n\nbody\n\n## Exit Criteria\n\n- [ ] thing\n"
        assert has_exit_criteria(text) is True

    def test_detects_deeper_heading(self) -> None:
        """A deeper ``### Exit Criteria`` heading still counts."""
        assert has_exit_criteria("### Exit Criteria\n") is True

    def test_absent_when_missing(self) -> None:
        """A skill with no exit-criteria heading is flagged."""
        assert has_exit_criteria("# Skill\n\njust a description\n") is False

    def test_prose_mention_does_not_count(self) -> None:
        """A passing mention in prose is not a heading and does not count."""
        text = "We should define exit criteria somewhere.\n"
        assert has_exit_criteria(text) is False

    def test_requires_heading_marker(self) -> None:
        """A bare line 'Exit Criteria' without '##' does not count."""
        assert has_exit_criteria("Exit Criteria\n\n- [ ] thing\n") is False


class TestEvaluateDrift:
    """The ratchet comparison for the missing-count."""

    def test_equal_to_baseline_passes(self) -> None:
        """At the baseline, the commit is allowed."""
        ok, _ = evaluate_drift(current=127, baseline=127)
        assert ok is True

    def test_below_baseline_passes(self) -> None:
        """Fewer missing files than baseline passes and nudges downward."""
        ok, message = evaluate_drift(current=120, baseline=127)
        assert ok is True
        assert "120" in message

    def test_above_baseline_fails(self) -> None:
        """A new skill without exit criteria blocks the commit."""
        ok, message = evaluate_drift(current=128, baseline=127)
        assert ok is False
        assert "128" in message and "127" in message


class TestSurfaceMatchesTheRule:
    """The guard walks only what the rule governs."""

    WITH = "---\nname: demo\n---\n\n## Exit Criteria\n\n- [ ] Observable\n"
    WITHOUT = "---\nname: demo\n---\n\nBody with no criteria.\n"

    def test_excludes_reference_documentation(self, tmp_path, monkeypatch) -> None:
        """
        Scenario: A SKILL.md lives under a plugin's docs tree
        Given a real skill and a documentation example
        When skill files are enumerated
        Then only the real skill is returned

        The rule's own "does not apply" list exempts reference
        documentation under ``docs/``, but the walk was a bare rglob over
        ``plugins/``. It therefore counted an example teaching
        hub-and-spoke structure as though it were a shipped skill, and
        that single file was the whole remaining backlog. Backfilling it
        would have papered over the real defect: the guard judged a wider
        surface than the rule governs.

        Exactly one SKILL.md in this repository sits under a ``docs/``
        path, so this exclusion removes that file and nothing else.
        """
        real = tmp_path / "p" / "skills" / "s" / "SKILL.md"
        real.parent.mkdir(parents=True)
        real.write_text(self.WITH, encoding="utf-8")
        example = tmp_path / "p" / "docs" / "examples" / "e" / "SKILL.md"
        example.parent.mkdir(parents=True)
        example.write_text(self.WITHOUT, encoding="utf-8")

        monkeypatch.setattr(gate, "PLUGINS_ROOT", tmp_path)
        assert gate.iter_skill_files() == [real]

    def test_excludes_vendored_virtualenvs(self, tmp_path, monkeypatch) -> None:
        """
        Scenario: A vendored venv carries a SKILL.md
        Given a plugin tree containing a .venv
        When skill files are enumerated
        Then no path from the venv is returned
        And vendored code is never judged by this guard
        """
        vendored = tmp_path / "p" / ".venv" / "pkg" / "SKILL.md"
        vendored.parent.mkdir(parents=True)
        vendored.write_text(self.WITHOUT, encoding="utf-8")

        monkeypatch.setattr(gate, "PLUGINS_ROOT", tmp_path)
        assert gate.iter_skill_files() == []

    def test_excludes_a_cache_tree_the_build_itself_creates(
        self, tmp_path, monkeypatch
    ) -> None:
        """
        Scenario: A build-created cache tree carries a vendored SKILL.md
        Given a plugin tree containing a .uv-cache
        When skill files are enumerated
        Then no path from the cache is returned

        ``plugins/memory-palace/Makefile`` sets
        ``UV_CACHE_DIR=$(PWD)/.uv-cache``, so ``make test`` creates this
        directory inside the plugin before the later ``make
        test-ecosystem`` step walks it. The vendored ``typer`` package
        ships a SKILL.md with no Exit Criteria, so a single ``make test``
        invocation made itself fail: the allowance had absorbed the stray
        file at 127 and could not at 0.

        Enumerating ``.venv`` and ``.uv-cache`` by name would leave the
        third instance of the category to be found the same way, so the
        exclusion is a rule about dot-directories rather than a list.
        """
        cached = tmp_path / "p" / ".uv-cache" / "archive-v0" / "x" / "SKILL.md"
        cached.parent.mkdir(parents=True)
        cached.write_text(self.WITHOUT, encoding="utf-8")

        monkeypatch.setattr(gate, "PLUGINS_ROOT", tmp_path)
        assert gate.iter_skill_files() == []


class TestRepositoryIsClean:
    """The live repository satisfies the rule at a zero allowance."""

    def test_no_skill_lacks_exit_criteria(self) -> None:
        """
        Scenario: The shipped skills satisfy the rule today
        Given every SKILL.md this guard walks
        When each is checked for an Exit Criteria heading
        Then none is missing one
        """
        missing = [
            path
            for path in gate.iter_skill_files()
            if not has_exit_criteria(path.read_text(encoding="utf-8"))
        ]
        assert missing == [], "\n".join(str(p) for p in missing)

    def test_committed_baseline_permits_nothing(self) -> None:
        """
        Scenario: The baseline records the cleared backlog
        Given the committed baseline file
        When its allowance is read
        Then it permits nothing

        A baseline left at 127 after the count fell to 1 is 126 skills of
        permission nobody meant to grant. The guard reported the drop on
        every run for months; nothing was listening.
        """
        assert gate._load_baseline() == 0

    def test_first_uncovered_skill_fails_the_gate(self) -> None:
        """
        Scenario: A new skill ships without Exit Criteria
        Given an allowance of zero
        When one file is missing the section
        Then the guard fails
        And the message names the rule that requires it

        At a zero allowance there is no slack to absorb a regression, so
        the illegal state is unrepresentable rather than capped.
        """
        ok, message = evaluate_drift(1, 0)
        assert not ok
        assert "skill-exit-criteria" in message


def _skills(tmp_path, *, covered: int, uncovered: int) -> list[Path]:
    paths = []
    for index in range(covered + uncovered):
        path = tmp_path / f"s{index}" / "SKILL.md"
        path.parent.mkdir()
        body = "## Exit Criteria\n- [ ] x\n" if index < covered else "# Skill\n"
        path.write_text(body, encoding="utf-8")
        paths.append(path)
    return paths


def test_count_missing_counts_only_skills_without_the_heading(tmp_path) -> None:
    """GIVEN two covered and three uncovered SKILL.md files
    WHEN they are counted
    THEN three are missing
    """
    assert gate.count_missing(_skills(tmp_path, covered=2, uncovered=3)) == 3


def test_count_missing_skips_an_unreadable_file(tmp_path) -> None:
    """GIVEN a path that cannot be read
    WHEN it is counted
    THEN it is skipped rather than counted as a regression
    """
    assert gate.count_missing([tmp_path / "gone" / "SKILL.md"]) == 0


def test_main_fails_when_missing_count_rises_above_baseline(
    tmp_path, monkeypatch, capsys
) -> None:
    """GIVEN a baseline of 1 and two uncovered skills
    WHEN the pre-commit gate runs
    THEN it exits 1
    """
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"max_missing_exit_criteria": 1}', encoding="utf-8")
    skills = _skills(tmp_path, covered=0, uncovered=2)
    monkeypatch.setattr(gate, "BASELINE_FILE", baseline)
    monkeypatch.setattr(gate, "iter_skill_files", lambda: skills)

    assert gate.main() == 1
    assert "[skill-exit-criteria-drift]" in capsys.readouterr().out


def test_main_passes_at_the_baseline(tmp_path, monkeypatch) -> None:
    """GIVEN a baseline of 2 and two uncovered skills
    WHEN the gate runs
    THEN it exits 0
    """
    baseline = tmp_path / "baseline.json"
    baseline.write_text('{"max_missing_exit_criteria": 2}', encoding="utf-8")
    skills = _skills(tmp_path, covered=1, uncovered=2)
    monkeypatch.setattr(gate, "BASELINE_FILE", baseline)
    monkeypatch.setattr(gate, "iter_skill_files", lambda: skills)

    assert gate.main() == 0


def test_an_unreadable_baseline_is_zero_so_any_gap_fails(tmp_path, monkeypatch) -> None:
    """GIVEN a corrupt baseline file and one uncovered skill
    WHEN the gate runs
    THEN the baseline reads as 0 and the gate fails closed
    """
    baseline = tmp_path / "baseline.json"
    baseline.write_text("{not json", encoding="utf-8")
    skills = _skills(tmp_path, covered=0, uncovered=1)
    monkeypatch.setattr(gate, "BASELINE_FILE", baseline)
    monkeypatch.setattr(gate, "iter_skill_files", lambda: skills)

    assert gate.main() == 1


def test_heading_shown_only_inside_a_fence_does_not_count() -> None:
    """A SKILL.md that only quotes the required format has no section."""
    text = "# Skill\n\n```markdown\n## Exit Criteria\n\n- [ ] x\n```\n"
    assert has_exit_criteria(text) is False


def test_real_heading_after_a_fenced_example_counts() -> None:
    """The example and the section can both be present."""
    text = "# Skill\n\n````markdown\n```\n## Exit Criteria\n```\n````\n\n## Exit Criteria\n"
    assert has_exit_criteria(text) is True


def test_inline_span_of_four_backticks_is_not_a_fence() -> None:
    """A line opening with ```` ```mermaid ```` is prose, not a fence opener."""
    text = "# Skill\n\n```` ```mermaid ```` block, which renders.\n\n## Exit Criteria\n"
    assert has_exit_criteria(text) is True
