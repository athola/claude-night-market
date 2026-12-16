"""The skill-improver reads back the causal hypotheses it records.

Step 6 of the agent records insights with category
``causal_hypothesis``. Step 0 loads improvement memory before a cycle,
so it must surface those hypotheses, or each cycle re-derives a cause
an earlier one already wrote down.
"""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest

from abstract.improvement_memory import ImprovementMemory

AGENT = Path(__file__).resolve().parents[1] / "agents" / "skill-improver.md"


def _step_zero_snippet() -> str:
    text = AGENT.read_text()
    section = text.split("### 0. Load Hyperagents data", 1)[1]
    match = re.search(r"```python\n(.*?)```", section, re.S)
    assert match, "step 0 has no python block"
    return match.group(1)


def test_step_zero_surfaces_recorded_hypotheses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Given a recorded hypothesis, when step 0 runs, then it is in the context."""
    monkeypatch.setenv("HOME", str(tmp_path))
    memory_file = tmp_path / ".claude/skills/improvement_memory.json"
    memory_file.parent.mkdir(parents=True)
    memory = ImprovementMemory(memory_file)
    memory.record_insight(
        skill_ref="imbue:proof-of-work",
        category="causal_hypothesis",
        insight="Failures trace to a missing PROOF.md check",
        evidence=["11/26 executions failed"],
    )

    snippet = tmp_path / "step_zero.py"
    snippet.write_text(_step_zero_snippet())
    context = runpy.run_path(str(snippet))["improvement_context"]
    assert isinstance(context, dict)
    hypotheses = context["causal_hypotheses"]["imbue:proof-of-work"]
    assert hypotheses[0]["insight"] == "Failures trace to a missing PROOF.md check"
