"""Stand-ins for abstract.tasks_manager_base when abstract is absent.

tasks_manager imports these only after the abstract import fails, so
the module that type-checks against abstract never redefines a name.
"""

from __future__ import annotations


# Provide a stub that reports unavailability
class TasksManagerBase:
    """Stub base when abstract plugin is unavailable."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        """Initialize stub."""
        raise RuntimeError("Task management requires the abstract plugin")


# Stubs so downstream references don't break at import time
class AmbiguityResult:
    """Stub for AmbiguityResult."""


class AmbiguityType:
    """Stub for AmbiguityType."""


class ResumeState:
    """Stub for ResumeState."""


TasksManager = TasksManagerBase


class TasksManagerConfig:
    """Stub for TasksManagerConfig."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        """Initialize stub."""


class TaskState:
    """Stub for TaskState."""


def detect_ambiguity(*args: object, **kwargs: object) -> None:
    """Stub for detect_ambiguity."""


def get_claude_code_version(*args: object, **kwargs: object) -> str:
    """Stub for get_claude_code_version."""
    return "unknown"


def is_tasks_available(*args: object, **kwargs: object) -> bool:
    """Stub for is_tasks_available."""
    return False


__all__ = [
    "AmbiguityResult",
    "AmbiguityType",
    "ResumeState",
    "TaskState",
    "TasksManager",
    "TasksManagerConfig",
    "detect_ambiguity",
    "get_claude_code_version",
    "is_tasks_available",
]
