"""Reversibility Score: how hard a decision is to undo, and the mode it gets.

The attune war-room playbook scores a decision on five dimensions, each
1 (reversible) to 5 (irreversible). RS is their sum over 25, so it runs
from 0.2 to 1.0, and it picks the deliberation mode: a cheap decision
gets one expert, an irreversible one gets the full council and Delphi.

A score at a threshold belongs to the lower mode, as the playbook's
``RS <= 0.40`` wording says. The profile names match the command's
``--thresholds`` flag.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

DIMENSIONS = (
    "reversal_cost",
    "time_lock_in",
    "blast_radius",
    "information_loss",
    "reputation_impact",
)

PROFILES: dict[str, dict[str, float]] = {
    "default": {"express": 0.40, "lightweight": 0.60, "full_council": 0.80},
    "fast": {"express": 0.50, "lightweight": 0.70, "full_council": 0.90},
    "cautious": {"express": 0.30, "lightweight": 0.50, "full_council": 0.70},
    "startup": {"express": 0.55, "lightweight": 0.75, "full_council": 0.90},
    "regulated": {"express": 0.25, "lightweight": 0.45, "full_council": 0.65},
}

# Mode, then the decision type the playbook names for it.
_ROUTES = (
    ("express", "Type 2"),
    ("lightweight", "Type 1B"),
    ("full_council", "Type 1A"),
)
_ABOVE_ALL = ("full_council_delphi", "Type 1A+")


def _checked(scores: Mapping[str, object]) -> dict[str, int]:
    unknown = sorted(set(scores) - set(DIMENSIONS))
    missing = [name for name in DIMENSIONS if name not in scores]
    if unknown or missing:
        raise ValueError(
            f"expected the five dimensions {', '.join(DIMENSIONS)}; "
            f"missing {missing or 'none'}, unknown {unknown or 'none'}"
        )
    checked: dict[str, int] = {}
    for name in DIMENSIONS:
        value = scores[name]
        # bool is an int subclass, and True is not a score.
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
            raise ValueError(f"{name} must be an integer from 1 to 5, got {value!r}")
        checked[name] = value
    return checked


def assess(scores: Mapping[str, object], profile: str = "default") -> dict[str, Any]:
    """Score a decision and route it to a deliberation mode.

    Raises ``ValueError`` for an unknown profile, a missing or unknown
    dimension, or a score that is not an integer from 1 to 5.
    """
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r}; choose from {sorted(PROFILES)}")
    checked = _checked(scores)
    thresholds = PROFILES[profile]
    rs = round(sum(checked.values()) / 25, 2)
    mode, decision_type = _ABOVE_ALL
    for candidate, candidate_type in _ROUTES:
        if rs <= thresholds[candidate]:
            mode, decision_type = candidate, candidate_type
            break
    return {
        "scores": checked,
        "rs": rs,
        "type": decision_type,
        "mode": mode,
        "profile": profile,
        "thresholds": dict(thresholds),
    }
