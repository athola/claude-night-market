"""Tests for the pressure-prose ratchet on shipped skills.

``abstract:scaffolding-audit`` counts the forced-process phrasing that
``.claude/rules/bounded-autonomy.md`` retires. This guard turns that count
into a default: no skill may carry more pressure hits than the committed
baseline allows, a skill absent from the baseline is allowed none, and
the baseline can only be rewritten downward.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    path = REPO_ROOT / "scripts" / "check_scaffolding_drift.py"
    spec = importlib.util.spec_from_file_location("check_scaffolding_drift", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_scaffolding_drift"] = module
    spec.loader.exec_module(module)
    return module


gate = _load()


class TestEvaluate:
    """A rise fails, a fall passes, a new skill gets no allowance."""

    def test_a_skill_above_its_allowance_fails(self) -> None:
        """GIVEN 3 hits against an allowance of 2 THEN one problem names it."""
        problems = gate.evaluate({"imbue:x": 3}, {"imbue:x": 2})
        assert len(problems) == 1
        assert "imbue:x" in problems[0]

    def test_a_new_skill_with_pressure_fails(self) -> None:
        """GIVEN a skill the baseline does not list THEN any hit fails."""
        assert gate.evaluate({"demo:new": 1}, {}) != []

    def test_a_fall_and_a_clean_skill_pass(self) -> None:
        """GIVEN fewer hits than allowed, or none THEN no problem."""
        assert gate.evaluate({"imbue:x": 1, "demo:new": 0}, {"imbue:x": 2}) == []


class TestTheTree:
    """The committed baseline holds for the committed skills."""

    def test_the_tree_is_within_its_baseline(self) -> None:
        """Every shipped skill is at or under its allowance."""
        current = gate.current_counts(REPO_ROOT)
        assert gate.evaluate(current, gate.load_baseline()) == []

    def test_the_baseline_lists_only_skills_with_pressure(self) -> None:
        """No zero entries: a skill at zero needs no allowance."""
        assert all(n > 0 for n in gate.load_baseline().values())


class TestUpdate:
    """``--update`` lowers the baseline and refuses to raise it."""

    def test_update_refuses_while_a_skill_is_over(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN a rise THEN --update writes nothing and exits 1."""
        baseline = tmp_path / "baseline.json"
        baseline.write_text(json.dumps({"max_pressure_hits": {"a:b": 1}}))
        monkeypatch.setattr(gate, "BASELINE_FILE", baseline)
        monkeypatch.setattr(gate, "current_counts", lambda root: {"a:b": 2})
        assert gate.main(["--update"]) == 1
        assert json.loads(baseline.read_text())["max_pressure_hits"] == {"a:b": 1}

    def test_update_records_a_fall(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN a fall to zero THEN --update drops the entry."""
        baseline = tmp_path / "baseline.json"
        baseline.write_text(json.dumps({"max_pressure_hits": {"a:b": 3, "c:d": 1}}))
        monkeypatch.setattr(gate, "BASELINE_FILE", baseline)
        monkeypatch.setattr(gate, "current_counts", lambda root: {"a:b": 0, "c:d": 1})
        assert gate.main(["--update"]) == 0
        assert json.loads(baseline.read_text())["max_pressure_hits"] == {"c:d": 1}


class TestCountingCost:
    """The gate reads only the skills it counts."""

    def test_counts_skip_the_repository_reference_index(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN an index that raises WHEN counting THEN counts still return.

        Inbound references feed the audit's verdict, never the pressure
        count, and building their index reads every file under plugins/.
        """
        scanner = gate._scanner()

        def refuse(root: Path) -> dict[str, tuple[str, ...]]:
            raise AssertionError(f"reference index built for {root}")

        monkeypatch.setattr(scanner, "_ref_index", refuse)
        monkeypatch.setattr(gate, "_scanner", lambda: scanner)
        counts = gate.current_counts(REPO_ROOT)
        assert counts
        assert all(isinstance(n, int) and n >= 0 for n in counts.values())

    def test_pressure_hits_match_the_full_audit(self) -> None:
        """GIVEN every shipped skill THEN the cheap count equals the audit's."""
        scanner = gate._scanner()
        for skill_dir in scanner.skill_dirs(REPO_ROOT / "plugins"):
            row = scanner.audit_skill(skill_dir, REPO_ROOT)
            assert scanner.pressure_hits(skill_dir) == row["pressure"], row["skill"]
