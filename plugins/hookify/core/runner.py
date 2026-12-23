"""Evaluate hookify rules for one event, whatever triggered it.

The Claude Code hook (``hooks/rule_guard.py``) and the command-line check
(``scripts/hookify_check.py``) both come through here, so a rule behaves
the same whether Claude Code, another agent, or a git hook asked.

Project rules are read from two folders in the project root:

- ``.claude/``, where Claude Code projects and ``install_rule.py`` keep
  them.
- ``.hookify/``, a folder that belongs to no particular agent. A rule
  here overrides a ``.claude/`` rule of the same name.

Both use the file name ``hookify.<name>.local.md``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config_loader import ConfigLoader
from .rule_engine import RuleEngine, RuleResult

__all__ = [
    "EVENTS",
    "NEUTRAL_RULES_DIR",
    "Evaluation",
    "evaluate",
    "project_rule_dirs",
]

#: The events a rule can watch, as ``RuleConfig.event`` names them.
EVENTS = ("bash", "file", "prompt", "stop")

#: The project folder for rules that belongs to no particular agent.
NEUTRAL_RULES_DIR = ".hookify"


def project_rule_dirs(project_dir: Path) -> list[Path]:
    """Return the project's rule folders, lowest priority first."""
    return [project_dir / ".claude", project_dir / NEUTRAL_RULES_DIR]


@dataclass
class Evaluation:
    """What the rules decided for one event."""

    results: list[RuleResult]
    message: str = ""
    blocked: bool = False
    load_errors: list[str] = field(default_factory=list)

    @property
    def decision(self) -> str:
        """``block``, ``warn`` or ``allow``."""
        if self.blocked:
            return "block"
        return "warn" if self.results else "allow"


def evaluate(event: str, context: dict[str, Any], project_dir: Path) -> Evaluation:
    """Run every bundled and project rule against one event."""
    if event not in EVENTS:
        raise ValueError(f"Unknown event {event!r}; expected one of {EVENTS}")
    dirs = project_rule_dirs(project_dir)
    # ConfigLoader reads one user folder, so the lower-priority folder is
    # loaded first and the higher one overrides by rule name.
    rules_by_name = {}
    load_errors: list[str] = []
    for index, rules_dir in enumerate(dirs):
        loader = ConfigLoader(user_rules_dir=rules_dir, include_bundled=index == 0)
        for rule in loader.load_all_rules():
            rules_by_name[rule.name] = rule
        load_errors.extend(loader.load_errors)
    engine = RuleEngine(list(rules_by_name.values()))
    results = engine.evaluate_event(event, context)
    return Evaluation(
        results=results,
        message=engine.format_messages(results) if results else "",
        blocked=engine.has_blocking_results(results) if results else False,
        load_errors=load_errors,
    )
