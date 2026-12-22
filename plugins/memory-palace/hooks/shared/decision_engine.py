"""Decision engine for research cache interception.

Determines whether to block, augment, or proceed with web
searches based on local cache matches, novelty scoring,
domain alignment, and autonomy governance.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .query_classifier import is_evergreen, needs_freshness


@dataclass(frozen=True)
class DecisionDeps:
    """Type references and tuning state injected to avoid circular imports.

    The hook owns the real enum/model classes. The decision engine takes
    them as data so it never imports back into the hook package.

    ``Any`` is deliberate and not replaceable by a ``Protocol`` here: each
    field (except ``novelty_by_redundancy``) holds a *class/enum object*
    rather than an instance, and the engine calls it as a constructor or
    reads its members. A ``Protocol`` describes instance shape, not the type
    object, so it cannot constrain these. Importing the concrete classes to
    type them is exactly the circular import this seam exists to break.
    """

    CacheInterceptDecision: Any
    AutonomyProfile: Any
    DomainAlignment: Any
    IntakeFlagPayload: Any
    RedundancyLevel: Any
    novelty_by_redundancy: dict[Any, float]


@dataclass(frozen=True)
class DecisionRequest:
    """Inputs for a single cache-interception decision."""

    query: str
    results: list[dict[str, Any]]
    mode: str
    config: dict[str, Any] | None = None
    autonomy_profile: Any | None = None


def classify_redundancy(score: float, redundancy_level_cls: Any) -> Any:
    """Map a match score to a RedundancyLevel enum value."""
    if score >= 0.9:
        return redundancy_level_cls.EXACT_MATCH
    if score >= 0.8:
        return redundancy_level_cls.HIGHLY_REDUNDANT
    if score >= 0.4:
        return redundancy_level_cls.PARTIAL_OVERLAP
    return redundancy_level_cls.NOVEL


def calculate_novelty_and_duplicates(
    results: list[dict[str, Any]],
    *,
    redundancy_level_cls: Any,
    novelty_by_redundancy: dict[Any, float],
) -> tuple[float, list[str]]:
    """Compute novelty score and collect duplicate entry IDs."""
    if not results:
        return 1.0, []

    best_score = float(results[0].get("match_score") or 0.0)
    redundancy = classify_redundancy(best_score, redundancy_level_cls)
    novelty = (
        novelty_by_redundancy.get(redundancy, 0.5) if redundancy is not None else 0.5
    )

    duplicate_entry_ids: list[str] = []
    for entry in results:
        entry_score = float(entry.get("match_score") or 0.0)
        if entry_score >= 0.9:
            entry_id = entry.get("entry_id")
            if entry_id:
                duplicate_entry_ids.append(entry_id)

    return max(0.0, min(novelty, 1.0)), duplicate_entry_ids


def detect_domain_alignment(
    query: str,
    domains: list[str],
    domain_alignment_cls: Any,
) -> Any:
    """Match query against configured domains of interest."""
    normalized_query = query.lower()
    matched = [
        domain for domain in domains if domain and domain.lower() in normalized_query
    ]
    return domain_alignment_cls(configured_domains=domains, matched_domains=matched)


def build_delta_reasoning(
    *,
    should_flag: bool,
    novelty_score: float,
    alignment: Any,
    duplicate_entry_ids: list[str],
    total_matches: int,
) -> str:
    """Build a human-readable reasoning string for intake decisions."""
    parts = [
        f"novelty_score={novelty_score:.2f}",
        f"total_matches={total_matches}",
        f"intake_flag={'on' if should_flag else 'off'}",
    ]

    if alignment.configured_domains:
        if alignment.is_aligned:
            parts.append(f"domains_aligned={','.join(alignment.matched_domains)}")
        else:
            parts.append("domains_aligned=none")

    if duplicate_entry_ids:
        parts.append(f"duplicates={','.join(duplicate_entry_ids[:3])}")

    return "; ".join(parts)


def finalize_decision(
    request: DecisionRequest,
    deps: DecisionDeps,
    *,
    decision: Any,
) -> Any:
    """Apply novelty scoring, domain alignment, and autonomy overrides."""
    cfg = request.config or {}
    novelty_score, duplicate_entry_ids = calculate_novelty_and_duplicates(
        request.results,
        redundancy_level_cls=deps.RedundancyLevel,
        novelty_by_redundancy=deps.novelty_by_redundancy,
    )
    alignment = detect_domain_alignment(
        request.query, cfg.get("domains_of_interest", []), deps.DomainAlignment
    )
    intake_threshold = int(cfg.get("intake_threshold", 70))

    effective_domains = alignment.matched_domains
    autonomy_profile = request.autonomy_profile
    if autonomy_profile is None:
        fallback_level = int(cfg.get("autonomy_level", 0) or 0)
        autonomy_profile = deps.AutonomyProfile(
            global_level=fallback_level, domain_controls={}
        )

    effective_level = autonomy_profile.effective_level_for(effective_domains)

    should_flag = decision.should_flag_for_intake
    if (
        should_flag
        and duplicate_entry_ids
        and novelty_score * 100 < intake_threshold
        and not alignment.is_aligned
    ):
        should_flag = False

    override_reason: str | None = None
    if should_flag:
        if duplicate_entry_ids and autonomy_profile.should_auto_approve_duplicates(
            effective_domains
        ):
            should_flag = False
            override_reason = "duplicate override"
        elif (
            decision.match_score is not None
            and decision.match_score >= 0.4
            and autonomy_profile.should_auto_approve_partial(effective_domains)
        ):
            should_flag = False
            override_reason = "partial match override"
        elif autonomy_profile.should_auto_approve_all(effective_domains):
            should_flag = False
            override_reason = "trusted override"

    delta_reasoning = build_delta_reasoning(
        should_flag=should_flag,
        novelty_score=novelty_score,
        alignment=alignment,
        duplicate_entry_ids=duplicate_entry_ids,
        total_matches=decision.total_matches,
    )

    payload = deps.IntakeFlagPayload(
        query=request.query,
        should_flag_for_intake=should_flag,
        novelty_score=novelty_score,
        domain_alignment=alignment,
        delta_reasoning=delta_reasoning,
        duplicate_entry_ids=duplicate_entry_ids,
    )

    decision.should_flag_for_intake = should_flag
    decision.novelty_score = novelty_score
    decision.aligned_domains = alignment.matched_domains
    decision.delta_reasoning = delta_reasoning
    decision.intake_payload = payload
    decision.autonomy_level = effective_level
    decision.autonomy_domains = alignment.matched_domains
    if override_reason:
        decision.context.append(
            f"[Autonomy L{effective_level}] Intake gating relaxed ({override_reason})."
        )
    return decision


def make_decision(request: DecisionRequest, deps: DecisionDeps) -> Any:
    """Make decision based on cache results and mode."""
    freshness_required = needs_freshness(request.query)
    evergreen_topic = is_evergreen(request.query)
    decision = deps.CacheInterceptDecision(
        action="proceed",
        freshness_required=freshness_required,
        evergreen_topic=evergreen_topic,
        total_matches=len(request.results),
    )

    if request.mode == "web_only":
        return finalize_decision(request, deps, decision=decision)

    best_match = request.results[0] if request.results else None

    if not best_match:
        if request.mode == "cache_only":
            decision.action = "block"
            msg = (
                "Memory Palace (cache_only mode): No local knowledge found"
                " for this query. Web search blocked. Consider switching to"
                " cache_first mode or adding knowledge manually."
            )
            decision.context.append(msg)
        else:
            # Nothing to say: a miss is flagged for intake and adds no
            # context. The notice it used to inject was 1,045 lines of
            # "No cached knowledge found" in 120 sessions.
            decision.should_flag_for_intake = True
        return finalize_decision(request, deps, decision=decision)

    match_score = best_match.get("match_score", 0.0)
    decision.match_score = match_score
    decision.match_strength = best_match.get("match_strength", "weak")

    if request.mode == "cache_only":
        decision.action = "block"
        if match_score >= 0.4:
            # The entries travel with the denial: they are all the session
            # gets, since the web call does not run.
            strength = "strong" if match_score > 0.8 else "partial"
            decision.context.append(
                f"Memory Palace (cache_only): Found {strength} match"
                f" ({match_score:.0%}). Web search blocked.",
            )
            decision.cached_entries = request.results[:3]
        else:
            decision.context.append(
                "Memory Palace (cache_only): Only weak matches found."
                " Web search blocked.",
            )
    elif match_score > 0.8:
        _handle_strong_match(
            decision,
            best_match,
            request,
            evergreen_topic=evergreen_topic,
            freshness_required=freshness_required,
        )
    elif match_score >= 0.4:
        _handle_partial_match(decision, best_match, request.mode, request.results)
    else:
        # A weak match is a miss as far as the session is concerned.
        decision.should_flag_for_intake = True

    return finalize_decision(request, deps, decision=decision)


def _handle_strong_match(
    decision: Any,
    best_match: dict[str, Any],
    request: DecisionRequest,
    *,
    evergreen_topic: bool,
    freshness_required: bool,
) -> None:
    """Apply decision logic for strong matches (>0.8) when web calls may run."""
    mode = request.mode
    results = request.results
    match_score = best_match.get("match_score", 0.0)

    # The title is external text, so it appears only inside the wrapped
    # entry that format_cached_entry_context builds, never in this line.
    if evergreen_topic or not freshness_required:
        # A hit never replaces the web call here (cache_only has already
        # blocked it): the cached entry began as a web page, and serving
        # it in place of a fresh fetch would let stored text stand in for
        # the source.
        if mode == "augment":
            decision.action = "augment"
            decision.context.append(
                f"Memory Palace: Found strong cached match"
                f" ({match_score:.0%}). Combining with web search.",
            )
            decision.cached_entries = results[:3]
        else:
            decision.action = "augment"
            decision.context.append(
                f"Memory Palace: Found strong cached match"
                f" ({match_score:.0%}). This may answer your question."
                " Proceeding with web verification.",
            )
            decision.cached_entries = results[:1]
    else:
        decision.action = "augment"
        decision.context.append(
            "Memory Palace: Found cached match but query needs fresh"
            " data. Combining cache with web search.",
        )
        decision.cached_entries = results[:2]


def _handle_partial_match(
    decision: Any,
    best_match: dict[str, Any],
    mode: str,
    results: list[dict[str, Any]],
) -> None:
    """Apply decision logic for partial matches (0.4-0.8) when web calls may run."""
    match_score = best_match.get("match_score", 0.0)

    # A hit never replaces the web call; see _handle_strong_match.
    if mode == "augment":
        decision.action = "augment"
        decision.context.append(
            f"Memory Palace: Found partial match ({match_score:.0%})."
            " Augmenting with web search.",
        )
        decision.cached_entries = results[:3]
    else:
        decision.action = "augment"
        decision.context.append(
            f"Memory Palace: Found partial match ({match_score:.0%})."
            " Injecting cached knowledge and proceeding with web"
            " search.",
        )
        decision.cached_entries = results[:2]
        decision.should_flag_for_intake = True
