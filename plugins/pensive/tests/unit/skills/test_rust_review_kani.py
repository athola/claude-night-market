"""The unsafe audit offers a bounded proof, and names how it can lie.

Kani checks every input up to a bound, which a test cannot. Its
``kani::assume`` narrows inputs the same way a weakened spec does, so the
guidance must make an assume a reviewed claim rather than a free pass
(docs/knowledge-corpus/formal-verification.md, spec gaming).
"""

from __future__ import annotations

from pathlib import Path

MODULE = (
    Path(__file__).resolve().parents[3]
    / "skills"
    / "rust-review-playbook"
    / "modules"
    / "unsafe-audit.md"
)


def _prose() -> str:
    return " ".join(MODULE.read_text().split())


def test_unsafe_audit_offers_a_kani_harness_with_its_install_steps() -> None:
    """GIVEN an unsafe block whose inputs are bounded.

    WHEN the audit suggests a stronger check than tests
    THEN it shows a Kani proof harness and how to install Kani
    """
    text = _prose()
    assert "#[kani::proof]" in text
    assert "kani::any()" in text
    assert "cargo install --locked kani-verifier" in text


def test_unsafe_audit_treats_every_assume_as_a_spec_claim() -> None:
    """GIVEN a harness that narrows inputs with kani::assume.

    WHEN a reviewer reads a successful verification
    THEN the guidance says each assume is reviewed as part of the spec
    """
    text = _prose()
    assert "Every `kani::assume` is part of the spec" in text


def test_unsafe_audit_states_the_unwinding_bound() -> None:
    """GIVEN a harness over a loop.

    WHEN the bound is too low or missing
    THEN the guidance names the unwinding failure and non-termination
    """
    text = _prose()
    assert "#[kani::unwind(" in text
    assert "unwinding assertion" in text
