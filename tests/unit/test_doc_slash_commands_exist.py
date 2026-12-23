"""A slash command shown in a plugin doc's code block exists.

/skill-logs documented options and an ``add`` subcommand that no code
implemented, and sanctum's /fix-workflow told the model to run
``/skill-logs add``. Docs also sent readers to /consolidate-docs,
/performance-report and /conserve:token-usage, none of which exist. A
model handed one improvises its output. This reads every line that opens
with a slash inside a fenced block of a command, skill or command-module
file, and of each plugin README.

A README also indexes its commands in a table, and two of those tables
kept advertising /fpf-review and /slop-scan after both commands were
removed. So a table row whose first cell is a backticked slash command is
read too.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PLUGINS = Path(__file__).resolve().parents[2] / "plugins"
_INVOCATION = re.compile(r"^\s*/([a-z][a-z0-9-]*)(?::([a-z][a-z0-9-]*))?(?=\s|$)")
_TABLE_ROW = re.compile(r"^\|\s*`/([a-z][a-z0-9-]*)(?::([a-z][a-z0-9-]*))?[`\s]")

# Claude Code's own commands, which no plugin defines.
_BUILTIN = frozenset(
    {
        "agents",
        "clear",
        "compact",
        "config",
        "context",
        "cost",
        "help",
        "hooks",
        "init",
        "mcp",
        "memory",
        "model",
        "permissions",
        "plugin",
        "rename",
        "resume",
        "review",
        "status",
    }
)


def _targets() -> tuple[set[str], set[str]]:
    bare: set[str] = set(_BUILTIN)
    named: set[str] = set()
    for command in PLUGINS.glob("*/commands/*.md"):
        bare.add(command.stem)
        named.add(f"{command.parts[-3]}:{command.stem}")
    for skill in PLUGINS.glob("*/skills/*/SKILL.md"):
        bare.add(skill.parent.name)
        named.add(f"{skill.parts[-4]}:{skill.parent.name}")
    for workflow in PLUGINS.glob("*/workflows/*.js"):
        bare.add(workflow.stem)
        named.add(f"{workflow.parts[-3]}:{workflow.stem}")
    return bare, named


def _docs() -> list[Path]:
    patterns = (
        "*/commands/**/*.md",
        "*/skills/**/*.md",
        "*/command-modules/**/*.md",
        "*/README.md",
    )
    return sorted({doc for pattern in patterns for doc in PLUGINS.glob(pattern)})


def _invocations(doc: Path) -> list[tuple[int, str, str | None]]:
    found = []
    fenced = False
    for number, line in enumerate(doc.read_text(encoding="utf-8").splitlines(), 1):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced and (match := _INVOCATION.match(line)):
            found.append((number, match.group(1), match.group(2)))
        elif not fenced and (match := _TABLE_ROW.match(line)):
            found.append((number, match.group(1), match.group(2)))
    return found


def test_the_scan_finds_invocations() -> None:
    """A regex that matched nothing would pass vacuously."""
    assert sum(len(_invocations(doc)) for doc in _docs()) > 100


@pytest.mark.parametrize("doc", _docs(), ids=lambda d: str(d.relative_to(PLUGINS)))
def test_shown_slash_commands_exist(doc: Path) -> None:
    bare, named = _targets()
    missing = [
        f"line {n}: /{a}" + (f":{b}" if b else "")
        for n, a, b in _invocations(doc)
        if (f"{a}:{b}" not in named if b else a not in bare)
    ]
    assert not missing, (
        f"{doc.relative_to(PLUGINS)} shows commands that do not exist: {missing}"
    )
