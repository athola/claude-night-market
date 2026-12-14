"""Ideation methods catalogue, diverse selector, and scoring.

This channel generalizes the single-method ``triz`` channel into a small
catalogue of ideation methods that port to technical problem-solving.
The design finding (see ``Skill(tome:ideate)`` Sources) is that the
value is the meta-pattern, not the method bundle:

- :func:`select_methods` picks methods from DIFFERENT categories so a
  single pass spans distinct reasoning modes.
- :func:`rotation_plan` schedules methods across passes so none repeats
  until the catalogue is exhausted. Code-backed rotation is the gap no
  prior art fills. Everyone else enforces it by prompt alone.
- :func:`score_idea` applies weighted scoring (per
  ``leyline:evaluation-framework``) with an anti-inflation rule: a high
  novelty claim without supporting evidence is capped.

Design rule from "The Price of Format" (arXiv 2505.18949): each method
carries a REASONING prompt, never a rigid output schema. Structuring the
output collapses the diversity the method is meant to create.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping
from importlib import resources
from types import MappingProxyType
from typing import Any

import yaml

# Weighted scoring criteria for technical ideas (weights sum to 1.0).
# Mirrors leyline:evaluation-framework's pattern with tome-specific axes.
# Read-only (MappingProxyType) so an importer cannot corrupt scoring
# process-wide by mutating a weight.
IDEATION_CRITERIA: Mapping[str, float] = MappingProxyType(
    {
        "novelty": 0.25,
        "fit": 0.20,
        "feasibility": 0.20,
        "simplicity": 0.15,
        "reversibility": 0.10,
        "impact": 0.10,
    }
)
# The weighted_total contract depends on the weights summing to 1.0; guard
# the invariant at import so an edit that breaks it fails loudly at import.
if abs(sum(IDEATION_CRITERIA.values()) - 1.0) >= 1e-9:
    raise ValueError("criteria weights must sum to 1.0")

# Anti-inflation: a novelty score at or above this is capped to the cap
# value unless the caller supplies evidence the idea is genuinely novel
# (the corpus-free analogue of creative-director's originality cap).
_NOVELTY_CLAIM_THRESHOLD = 8.0
_NOVELTY_CAP = 7.0

_METHODS_CACHE: list[dict[str, Any]] | None = None


def load_methods() -> list[dict[str, Any]]:
    """Load and cache the curated ideation methods catalogue.

    Returns:
        A list of method dicts in catalogue order, each with at least
        ``id``, ``name``, ``category``, ``evidence``, ``ports``, and
        ``prompt``.

    Raises:
        ValueError: If the bundled data file is missing, empty, or holds a
            method without an ``id``. An empty catalogue silently disables
            the channel, so it is treated as a packaging bug, not a valid
            state (issue #569).
    """
    global _METHODS_CACHE
    if _METHODS_CACHE is not None:
        return _METHODS_CACHE

    data_file = resources.files("tome.channels.ideation_data").joinpath("methods.yaml")
    raw = yaml.safe_load(data_file.read_text(encoding="utf-8")) or {}
    methods = list(raw.get("methods", []))
    if not methods:
        raise ValueError(
            "ideation methods catalogue is empty or missing; expected a "
            "non-empty 'methods' list in methods.yaml"
        )
    for index, method in enumerate(methods):
        if not method.get("id"):
            raise ValueError(
                f"ideation method at index {index} is missing a required 'id'"
            )
    _METHODS_CACHE = methods
    return _METHODS_CACHE


def get_method(method_id: str) -> dict[str, Any] | None:
    """Return the method with ``method_id``, or ``None`` if absent."""
    for method in load_methods():
        if method.get("id") == method_id:
            return method
    return None


def list_categories() -> list[str]:
    """Return the distinct categories in catalogue first-appearance order."""
    seen: list[str] = []
    for method in load_methods():
        category = method.get("category", "")
        if category and category not in seen:
            seen.append(category)
    return seen


def _diverse_order(methods: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reorder methods round-robin across categories.

    The result interleaves categories so any prefix spans as many
    distinct categories as possible. Order within a category is the
    catalogue order. Deterministic.
    """
    by_category: dict[str, list[dict[str, Any]]] = {}
    for method in methods:
        by_category.setdefault(method.get("category", ""), []).append(method)

    ordered: list[dict[str, Any]] = []
    while by_category:
        for category in list(by_category):
            bucket = by_category[category]
            ordered.append(bucket.pop(0))
            if not bucket:
                del by_category[category]
    return ordered


def select_methods(
    n: int,
    exclude: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Select up to ``n`` methods spanning distinct categories.

    The first ``len(categories)`` picks each come from a different
    category, so a single pass spans distinct reasoning modes. Pass the
    ids used in a prior pass via ``exclude`` to rotate.

    Args:
        n: Maximum number of methods to return.
        exclude: Method ids to skip (for rotation across passes).

    Returns:
        Up to ``n`` method dicts, deterministically ordered, no
        duplicates.
    """
    excluded = set(exclude or ())
    candidates = [m for m in load_methods() if m.get("id") not in excluded]
    return _diverse_order(candidates)[: max(0, n)]


def rotation_plan(passes: int, n_per_pass: int) -> list[list[str]]:
    """Schedule method ids across passes, avoiding repeats until exhausted.

    Walks the category-diverse ordering, handing out ``n_per_pass`` ids
    per pass and wrapping to the start only after every method has been
    used once. The no-repeat-until-exhausted guarantee holds across the
    flattened schedule; within a single pass it requires
    ``n_per_pass <= len(catalogue)``, since a pass cannot contain more
    distinct methods than the catalogue holds.

    Args:
        passes: Number of passes to schedule.
        n_per_pass: Methods per pass. Pass a value no larger than the
            catalogue size to keep each pass repeat-free.

    Returns:
        A list of ``passes`` lists, each holding ``n_per_pass`` ids.
    """
    order = [m["id"] for m in _diverse_order(load_methods())]
    if not order:
        return [[] for _ in range(max(0, passes))]

    plan: list[list[str]] = []
    cursor = 0
    for _ in range(max(0, passes)):
        current: list[str] = []
        for _ in range(max(0, n_per_pass)):
            current.append(order[cursor % len(order)])
            cursor += 1
        plan.append(current)
    return plan


def score_idea(
    scores: dict[str, float],
    novelty_evidence: bool = False,
) -> dict[str, Any]:
    """Compute a weighted idea score with an anti-inflation novelty cap.

    Args:
        scores: Per-criterion scores (0 to 10) keyed by the criteria in
            :data:`IDEATION_CRITERIA`. Missing criteria default to 0.
        novelty_evidence: True if the caller has concrete evidence the
            idea is novel (for example, no prior art found). When False,
            a novelty score at or above the claim threshold is capped.

    Returns:
        Dict with ``weighted_total`` (float), ``adjusted_scores`` (the
        scores after any cap), and ``capped`` (bool).
    """
    adjusted = {
        criterion: float(scores.get(criterion, 0.0)) for criterion in IDEATION_CRITERIA
    }

    capped = False
    if (
        not novelty_evidence
        and adjusted.get("novelty", 0.0) >= _NOVELTY_CLAIM_THRESHOLD
    ):
        adjusted["novelty"] = _NOVELTY_CAP
        capped = True

    weighted_total = sum(
        adjusted[criterion] * weight for criterion, weight in IDEATION_CRITERIA.items()
    )

    return {
        "weighted_total": weighted_total,
        "adjusted_scores": adjusted,
        "capped": capped,
    }


def _parse_exclude(value: str) -> list[str]:
    """Split a comma list of method ids, refusing ids not in the catalogue."""
    ids = [part.strip() for part in value.split(",") if part.strip()]
    unknown = [i for i in ids if get_method(i) is None]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown method ids: {', '.join(unknown)}")
    return ids


def _parse_scores(value: str) -> dict[str, float]:
    """Parse a JSON object of criterion scores, refusing unknown criteria."""
    try:
        scores = json.loads(value)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(
            f"scores must be a JSON object: {exc}"
        ) from exc
    if not isinstance(scores, dict):
        raise argparse.ArgumentTypeError("scores must be a JSON object")
    unknown = sorted(set(scores) - set(IDEATION_CRITERIA))
    if unknown:
        raise argparse.ArgumentTypeError(
            f"unknown criteria {unknown}; expected {sorted(IDEATION_CRITERIA)}"
        )
    return {k: float(v) for k, v in scores.items()}


def main(argv: list[str] | None = None) -> int:
    """``python -m tome.channels.ideation select|plan|score``; prints JSON."""
    parser = argparse.ArgumentParser(prog="python -m tome.channels.ideation")
    sub = parser.add_subparsers(dest="command", required=True)
    select = sub.add_parser("select", help="methods spanning distinct categories")
    select.add_argument("--n", type=int, required=True)
    select.add_argument("--exclude", type=_parse_exclude, default=[])
    plan = sub.add_parser("plan", help="a rotation across passes")
    plan.add_argument("--passes", type=int, required=True)
    plan.add_argument("--n", type=int, required=True)
    score = sub.add_parser("score", help="weighted score with the novelty cap")
    score.add_argument("--scores", type=_parse_scores, required=True)
    score.add_argument("--novelty-evidence", action="store_true")
    args = parser.parse_args(argv)

    result: Any
    if args.command == "select":
        result = select_methods(args.n, exclude=args.exclude)
    elif args.command == "plan":
        result = [
            [get_method(method_id) for method_id in pass_ids]
            for pass_ids in rotation_plan(args.passes, args.n)
        ]
    else:
        result = score_idea(args.scores, novelty_evidence=args.novelty_evidence)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
