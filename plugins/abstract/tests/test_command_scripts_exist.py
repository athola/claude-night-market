"""Every plugin script a command, agent or skill runs must exist.

``/hooks-eval`` called ``scripts/hooks_eval/hooks_auditor.py``, which was
never written, so the command failed on every run. This pins the class:
a ``python3 ${CLAUDE_PLUGIN_ROOT}/scripts/...`` call in shipped prose
resolves to a file in this plugin.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
# A ``python3`` invocation: hooks.json examples for a reader's own plugin
# name scripts that plugin would ship, not this one.
SCRIPT_REF = re.compile(r'python3 "?\$\{CLAUDE_PLUGIN_ROOT\}/(scripts/[\w./-]+\.py)')


def _references() -> list[tuple[str, str]]:
    refs = set()
    for folder in ("commands", "agents", "skills"):
        for doc in (PLUGIN_ROOT / folder).rglob("*.md"):
            for match in SCRIPT_REF.finditer(doc.read_text(encoding="utf-8")):
                refs.add((str(doc.relative_to(PLUGIN_ROOT)), match.group(1)))
    return sorted(refs)


def test_hooks_eval_runs_existing_validators() -> None:
    refs = {script for doc, script in _references() if doc == "commands/hooks-eval.md"}
    assert refs == {"scripts/validate_plugin.py", "scripts/hook_validator.py"}


@pytest.mark.parametrize(("doc", "script"), _references())
def test_referenced_script_exists(doc: str, script: str) -> None:
    assert (PLUGIN_ROOT / script).is_file(), f"{doc} runs missing {script}"
