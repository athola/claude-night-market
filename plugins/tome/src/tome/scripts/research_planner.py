"""Create a ResearchPlan from a DomainClassification.

Channel inclusion comes from each channel card's ``min_depth``
(``tome.channels.cards``): code and discourse at every depth, academic
and web from medium, triz from deep.

Weights for the active channels are taken from the classification and
renormalised so they sum to exactly 1.0.

Budget (estimated token usage):
- light:   2000
- medium:  4000
- deep:    6000
- maximum: 8000
"""

from __future__ import annotations

import argparse
import json

from tome.channels.cards import CHANNEL_CARDS, DEPTH_ORDER
from tome.models import DomainClassification, Finding, ResearchPlan
from tome.scripts.domain_classifier import classify, known_domains
from tome.synthesis.quality import OUTCOME_EMPTY, OUTCOME_OK

_BUDGET: dict[str, int] = {
    "light": 2000,
    "medium": 4000,
    "deep": 6000,
    "maximum": 8000,
}


def plan(classification: DomainClassification) -> ResearchPlan:
    """Create a ResearchPlan from *classification*.

    The active channel set is determined by TRIZ depth. Weights for
    inactive channels are dropped and the remaining weights are
    renormalised to sum to 1.0.
    """
    depth_ord = DEPTH_ORDER.get(classification.triz_depth, 0)

    channels: list[str] = [
        card.name for card in CHANNEL_CARDS if depth_ord >= DEPTH_ORDER[card.min_depth]
    ]

    # Slice and renormalise weights for the active channels only.
    raw: dict[str, float] = {
        ch: classification.channel_weights.get(ch, 0.0) for ch in channels
    }
    total = sum(raw.values())
    if total == 0.0:
        # Fallback: equal weights when all source weights are zero.
        normalised: dict[str, float] = {ch: 1.0 / len(channels) for ch in channels}
    else:
        normalised = {ch: w / total for ch, w in raw.items()}

    return ResearchPlan(
        channels=channels,
        weights=normalised,
        triz_depth=classification.triz_depth,
        estimated_budget=_BUDGET.get(classification.triz_depth, 2000),
    )


def replan(
    original: ResearchPlan,
    partial_results: dict[str, list[Finding]],
    outcomes: dict[str, str] | None = None,
) -> ResearchPlan:
    """Adjust channel weights based on partial results.

    Channels that yielded more findings gain weight. Channels that
    searched cleanly and returned nothing lose weight. When no channel
    found anything and none was more informative than another, the
    original weights come back unchanged.

    ``outcomes`` (from ``tome.synthesis.quality.channel_outcomes``)
    decides which zero counts as evidence. Without it, every empty
    channel is down-weighted, which is right for a channel that ran and
    found nothing and backwards for one that never ran: an outage would
    teach the next pass to query the broken source less. A channel whose
    outcome is not ``ok`` or ``empty`` keeps its original weight,
    because nothing was learned about its usefulness for this topic.

    Args:
        original: The plan from the first research pass.
        partial_results: Channel name to findings list.
        outcomes: Channel name to derived status. Optional. Callers
            written before outcome tracking keep the old behavior.

    Returns:
        A new ResearchPlan with adjusted weights.
    """
    if not original.channels:
        return original

    outcomes = outcomes or {}
    # A channel is re-weightable only when its zero is informative.
    # Absent outcomes every channel qualifies, which is the old rule.
    informative = {
        ch: outcomes.get(ch, OUTCOME_EMPTY) in (OUTCOME_OK, OUTCOME_EMPTY)
        for ch in original.channels
    }

    counts = {ch: len(partial_results.get(ch, [])) for ch in original.channels}
    total_findings = sum(counts.values())

    # Blend: 50% original weight + 50% proportional to findings, but
    # only for channels whose emptiness means something. With no
    # findings anywhere every informative share is zero, so a cleanly
    # empty channel still loses weight beside broken ones, and an
    # all-broken round leaves the learned weights as they were.
    raw: dict[str, float] = {}
    for ch in original.channels:
        if not informative[ch]:
            raw[ch] = original.weights.get(ch, 0.0)
            continue
        proportion = counts[ch] / total_findings if total_findings else 0.0
        raw[ch] = 0.5 * original.weights.get(ch, 0.0) + 0.5 * proportion

    total = sum(raw.values())
    weights = (
        {ch: w / total for ch, w in raw.items()}
        if total
        else {ch: 1.0 / len(original.channels) for ch in original.channels}
    )

    return ResearchPlan(
        channels=list(original.channels),
        weights=weights,
        triz_depth=original.triz_depth,
        estimated_budget=original.estimated_budget,
    )


def main(argv: list[str] | None = None) -> int:
    """``python -m tome.scripts.research_planner --topic T [--domain D]``.

    Prints the classification and the plan built from it as JSON.
    """
    parser = argparse.ArgumentParser(prog="python -m tome.scripts.research_planner")
    parser.add_argument("--topic", required=True)
    parser.add_argument("--domain", choices=known_domains())
    args = parser.parse_args(argv)
    classification = classify(args.topic, args.domain)
    report = {
        "topic": args.topic,
        "override": args.domain is not None,
        "classification": classification.to_dict(),
        "plan": plan(classification).to_dict(),
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
