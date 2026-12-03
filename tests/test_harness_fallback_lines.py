"""Hot-path skills keep a fallback for harnesses without Claude Code tools.

Skills and commands are mirrored into Cursor and Codex, where the Agent
tool, AskUserQuestion and TodoWrite may not exist. A mirrored file cannot
follow a pointer to another plugin's module, so each fallback has to sit
in the file that needs it. Each phrase below is unique to the added line:
deleting the fallback turns its case red.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

FALLBACKS = [
    (
        "plugins/pensive/skills/unified-review-playbook/SKILL.md",
        "sequential, not isolated",
    ),
    (
        "plugins/pensive/skills/unified-review-playbook/modules/"
        "review-workflow-core.md",
        "TaskCreate or TodoWrite when the session offers them",
    ),
    (
        "plugins/tome/skills/research-playbook/SKILL.md",
        "run each channel inline in turn",
    ),
    (
        "plugins/sanctum/skills/do-issue-playbook/modules/parallel-execution.md",
        "Without a subagent tool, run as `--scope minor`",
    ),
    (
        "plugins/conserve/skills/clear-context/SKILL.md",
        "start a fresh session that reads",
    ),
    (
        "plugins/minister/commands/create-issue.md",
        "ask in plain text and wait for the reply",
    ),
    (
        "plugins/pensive/skills/harden-playbook/SKILL.md",
        "ask in plain text and wait for the reply",
    ),
    (
        "plugins/scribe/skills/voice-review-playbook/SKILL.md",
        "run each reviewer inline in turn",
    ),
]


@pytest.mark.parametrize(("relpath", "phrase"), FALLBACKS)
def test_hot_path_keeps_its_non_claude_code_fallback(relpath: str, phrase: str) -> None:
    text = " ".join((ROOT / relpath).read_text().split())
    assert phrase in text, f"{relpath} lost its fallback: {phrase!r}"
