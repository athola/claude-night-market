"""Resolve the directories and files this plugin reads and writes.

These helpers lived in ``utils``, which imports PyYAML and the
frontmatter processor to do its own work. That made pure path
lookups unreachable from a hook: hooks run under whatever ``python3``
the operator's PATH resolves, which carries the standard library and
nothing else, so ``pre_skill_execution`` and ``skill_execution_logger``
raised ``ModuleNotFoundError`` before reading their payload.

Nothing here imports outside the standard library, and nothing should.
``utils`` re-exports every one, so each existing caller is unchanged.
``tests/test_hooks_import_without_project_deps.py`` at the repository
root holds the invariant.
"""

from __future__ import annotations

import os
from pathlib import Path

__all__ = [
    "get_claude_home",
    "get_config_dir",
    "get_experience_library_dir",
    "get_improvement_queue_path",
    "get_learnings_path",
    "get_log_directory",
    "get_observability_dir",
]


def get_claude_home() -> Path:
    """Return the Claude Code home.

    CLAUDE_CONFIG_DIR is the variable Claude Code itself documents for
    relocating its config dir, so it wins. CLAUDE_HOME is this repo's own
    override (D-04). An empty value counts as unset: ``Path("")`` is the
    working directory.
    """
    for name in ("CLAUDE_CONFIG_DIR", "CLAUDE_HOME"):
        value = os.environ.get(name)
        if value:
            return Path(value)
    return Path.home() / ".claude"


def get_log_directory(*, create: bool = False) -> Path:
    """Get the skill execution log directory.

    Respects CLAUDE_HOME env var for non-standard installations.

    Args:
        create: If True, create the directory if it doesn't exist.

    Returns:
        Path to ~/.claude/skills/logs/ (or $CLAUDE_HOME/skills/logs/).

    """
    log_base = get_claude_home() / "skills" / "logs"
    if create:
        log_base.mkdir(parents=True, exist_ok=True)
    return log_base


def get_config_dir(*, create: bool = False) -> Path:
    """Get the discussions config directory.

    Args:
        create: If True, create the directory if it doesn't exist.

    Returns:
        Path to ~/.claude/skills/discussions/ (or
        ``$CLAUDE_HOME/skills/discussions/``).

    """
    config_dir = get_claude_home() / "skills" / "discussions"
    if create:
        config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_observability_dir(*, create: bool = False) -> Path:
    """Get the skill observability state directory.

    Respects CLAUDE_HOME like the other dir helpers (D-04).

    Args:
        create: If True, create the directory if it doesn't exist.

    Returns:
        Path to ~/.claude/skills/observability/ (or
        ``$CLAUDE_HOME/skills/observability/``).

    """
    state_dir = get_claude_home() / "skills" / "observability"
    if create:
        state_dir.mkdir(parents=True, exist_ok=True)
    return state_dir


def get_learnings_path() -> Path:
    """Get the path to the LEARNINGS.md file.

    Respects CLAUDE_HOME the same way :func:`get_log_directory` does, so
    a non-standard installation keeps its logs and its learnings under
    one root.

    Returns:
        Path to ~/.claude/skills/LEARNINGS.md (or under $CLAUDE_HOME).

    """
    return get_claude_home() / "skills" / "LEARNINGS.md"


def get_experience_library_dir() -> Path:
    """Get the experience library root (ADR-0006, component 6).

    Not created here: constructing an ``ExperienceLibrary`` creates it,
    so a reader checks ``is_dir()`` first and must not leave empty
    directories behind.

    Returns:
        Path to ~/.claude/skills/experience-library/ (or under $CLAUDE_HOME).

    """
    return get_claude_home() / "skills" / "experience-library"


def get_improvement_queue_path(claude_home: Path | None = None) -> Path:
    """Get the improvement queue file the monitor and the recorder share.

    Args:
        claude_home: Root to resolve under. Defaults to ``CLAUDE_HOME``
            or ``~/.claude``.

    Returns:
        Path to ``skills/improvement-queue.json`` under that root.

    """
    return (claude_home or get_claude_home()) / "skills" / "improvement-queue.json"
