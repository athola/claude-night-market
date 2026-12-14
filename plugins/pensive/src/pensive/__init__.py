"""Expose Pensive code review skills.

Attributes resolve lazily (PEP 562). A caller that wants only
``pensive.skills.tiered_audit`` or ``pensive.harden``, such as
``scripts/tiered_audit.py`` running under the system Python, must not
import every analyzer to get it. Loading that file by path instead
gave the same dataclass two module identities.
"""

from __future__ import annotations

import importlib
from typing import Any

_EXPORTS: dict[str, str] = {
    "EscalationFlag": "pensive.skills",
    "PerformanceReviewSkill": "pensive.skills",
    "RustReviewSkill": "pensive.skills",
    "Tier1Results": "pensive.skills",
    "should_escalate_to_tier2": "pensive.skills",
}

__all__ = [
    "EscalationFlag",
    "PerformanceReviewSkill",
    "RustReviewSkill",
    "Tier1Results",
    "should_escalate_to_tier2",
]

__version__ = "1.11.0"


def __getattr__(name: str) -> Any:
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(importlib.import_module(module_name), name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_EXPORTS))
