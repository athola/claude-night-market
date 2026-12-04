"""The differential check against old code must stay stated where it is used.

Measured 2026-12-04 (docs/knowledge-corpus/formal-verification.md): a
Hypothesis comparison of old and new code caught two refactor mutants that
CrossHair either missed or reported as a pass, and the shape of the
differing inputs separated a correct fix from one that special-cased the
failing test. Each assertion anchors on a clause unique to that guidance.
"""

from __future__ import annotations

from pathlib import Path

SKILLS = Path(__file__).resolve().parents[3] / "skills"
VERIFIER_INTEGRITY = SKILLS / "proof-of-work" / "modules" / "verifier-integrity.md"
JUSTIFY = SKILLS / "justify-playbook" / "SKILL.md"


def _prose(path: Path) -> str:
    """Join wrapped lines so an anchor survives an 80-column rewrap."""
    return " ".join(path.read_text().split())


def test_verifier_integrity_treats_the_old_code_as_the_spec() -> None:
    """GIVEN a change that replaces code which already runs.

    WHEN the verifier guidance says what to check it against
    THEN it names the old version as the spec and an empty set for a refactor
    """
    text = _prose(VERIFIER_INTEGRITY)
    assert "the old version is a spec nobody has to write" in text
    assert "For a refactor the differing set must be empty" in text


def test_verifier_integrity_flags_a_fix_that_special_cases_the_test() -> None:
    """GIVEN a bug fix that turns the failing test green.

    WHEN every input it changes carries the failing test's literal
    THEN the guidance names that as a special case of the test
    """
    text = _prose(VERIFIER_INTEGRITY)
    assert "every differing input carries the failing test's literal" in text


def test_verifier_integrity_warns_against_gating_on_crosshair_exit_code() -> None:
    """GIVEN CrossHair, which exited 0 on a false contract it could not decide.

    WHEN a reader considers it as a gate
    THEN the guidance says its exit code is not a pass
    """
    text = _prose(VERIFIER_INTEGRITY)
    assert "Never gate on CrossHair's exit code" in text


def test_verifier_integrity_says_the_generator_becomes_the_spec() -> None:
    """GIVEN a differential test whose input strategy is narrow.

    WHEN the guidance explains what can make the check hollow
    THEN it names the generator as the remaining spec
    """
    text = _prose(VERIFIER_INTEGRITY)
    assert "The generator is now the spec" in text


def test_justify_checks_which_inputs_a_fix_changes() -> None:
    """GIVEN a fix justified against the simplest safe change.

    WHEN the playbook audits it
    THEN it asks which inputs the fix changes and points at the guard
    """
    text = _prose(JUSTIFY)
    assert "Patch scope" in text
    assert "proof-of-work/modules/verifier-integrity.md" in text
    assert "differing inputs" in text
