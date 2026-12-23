"""The bundled prompt rules fire on the phrasing people actually type.

The rule engine searches without IGNORECASE, so a lowercase literal
missed every prompt that starts with a capital letter, and the campsite
rule needed a literal dot in "pull.request".
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hookify.core.config_loader import ConfigLoader
from hookify.core.rule_engine import RuleEngine

RULES = Path(__file__).parent.parent / "skills" / "rule-catalog" / "rules"


def _fires(relative: str, prompt: str) -> bool:
    rule = ConfigLoader(include_bundled=True).load_rule(RULES / relative, "bundled")
    results = RuleEngine([rule]).evaluate_event("prompt", {"user_prompt": prompt})
    return any(r.matched for r in results)


@pytest.mark.parametrize(
    ("relative", "prompt"),
    [
        ("documentation/require-slop-scan-for-docs.md", "Write a tutorial for the CLI"),
        ("workflow/plan-before-large-dispatch.md", "Audit the codebase for dead code"),
        ("workflow/enforce-scope-guard.md", "Implement the export feature"),
        ("stewardship/campsite-check.md", "Commit and push"),
        ("stewardship/campsite-check.md", "open a pull request"),
        ("stewardship/campsite-check.md", "/prepare-pr"),
    ],
)
def test_prompt_rule_fires(relative: str, prompt: str) -> None:
    assert _fires(relative, prompt)


def test_campsite_rule_ignores_unrelated_words() -> None:
    assert not _fires("stewardship/campsite-check.md", "What is a prism?")
