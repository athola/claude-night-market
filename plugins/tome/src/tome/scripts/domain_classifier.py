"""Classify a research topic string into a domain category.

Uses keyword frequency matching against per-domain vocabularies.
The domain with the highest keyword hit count wins, provided it
meets a minimum match count and confidence threshold. Otherwise
the topic falls back to the "general" domain.
"""

from __future__ import annotations

import re

from tome.models import DomainClassification

# ---------------------------------------------------------------------------
# Domain vocabularies
# ---------------------------------------------------------------------------

_DOMAIN_KEYWORDS: dict[str, list[str]] = {
    "ui-ux": [
        "react",
        "vue",
        "angular",
        "css",
        "tailwind",
        "component",
        "layout",
        "design",
        "responsive",
        "accessibility",
        "ux",
        "frontend",
        "widget",
    ],
    "algorithm": [
        "sort",
        "search",
        "graph",
        "tree",
        "hash",
        "dynamic programming",
        "complexity",
        "optimization",
        "pathfinding",
        "scheduling",
        "concurrent",
        "async",
        "parallel",
        "pattern",
        "consensus",
        "algorithm",
    ],
    "architecture": [
        "microservice",
        "monolith",
        "event-driven",
        "cqrs",
        "hexagonal",
        "layered",
        "api gateway",
        "service mesh",
        "distributed",
        "scalability",
        "load balancing",
    ],
    "data-structure": [
        "cache",
        "eviction",
        "index",
        "b-tree",
        "skip list",
        "bloom filter",
        "trie",
        "queue",
        "stack",
        "heap",
        "linked list",
    ],
    "scientific": [
        "physics",
        "chemistry",
        "biology",
        "simulation",
        "numerical",
        "differential equation",
        "finite element",
        "monte carlo",
        "neural network",
        "deep learning",
        "machine learning",
    ],
    "financial": [
        "trading",
        "portfolio",
        "risk",
        "pricing",
        "options",
        "derivatives",
        "backtesting",
        "quantitative",
        "market",
        "volatility",
        "hedge",
    ],
    "devops": [
        "ci/cd",
        "docker",
        "kubernetes",
        "terraform",
        "ansible",
        "monitoring",
        "logging",
        "deployment",
        "pipeline",
        "infrastructure",
    ],
    "ai-agents": [
        "agent",
        "llm",
        "prompt",
        "embedding",
        "retrieval",
        "rag",
        "memory",
        "recall",
        "context window",
        "fine-tuning",
        "transformer",
        "inference",
        "vector database",
        "semantic search",
        "hallucination",
        "session memory",
        "agentic",
        "multi-agent",
        "toolset",
        "tool card",
        "tool use",
        "verifier",
        "tool-using",
        "orchestrat",
    ],
    # Method and framework topics. ADR-0024's own topic abstained to
    # general with one candidate, and the plan dropped triz while
    # researching TRIZ.
    "methodology": [
        "triz",
        "inventive",
        "ideation",
        "brainstorm",
        "methodology",
        "heuristic",
        "problem-solving",
        "problem solving",
        "design thinking",
        "research method",
        "inventive framework",
        "morphological",
        "scamper",
    ],
    "security": [
        "encryption",
        "authentication",
        "authorization",
        "vulnerability",
        "penetration",
        "xss",
        "sql injection",
        "csrf",
        "tls",
        "certificate",
    ],
}

# ---------------------------------------------------------------------------
# TRIZ depth per domain
# ---------------------------------------------------------------------------

_DEPTH_RANK: dict[str, int] = {"light": 0, "medium": 1, "deep": 2, "maximum": 3}

# Match count at which purity is trusted at face value. Below it,
# confidence is scaled down: two hits in one domain is thin evidence
# even though it is perfectly pure.
_CONFIDENT_MATCHES = 3

_TRIZ_DEPTH: dict[str, str] = {
    "ui-ux": "light",
    "algorithm": "medium",
    "architecture": "medium",
    "data-structure": "deep",
    "scientific": "deep",
    "financial": "medium",
    "devops": "light",
    "security": "medium",
    "ai-agents": "deep",
    "methodology": "deep",
    "general": "light",
}

# ---------------------------------------------------------------------------
# Channel weights per domain
# ---------------------------------------------------------------------------

_CHANNEL_WEIGHTS: dict[str, dict[str, float]] = {
    "ui-ux": {
        "code": 0.315,
        "discourse": 0.360,
        "academic": 0.135,
        "web": 0.100,
        "triz": 0.090,
    },
    "algorithm": {
        "code": 0.225,
        "discourse": 0.180,
        "academic": 0.360,
        "web": 0.100,
        "triz": 0.135,
    },
    "architecture": {
        "code": 0.270,
        "discourse": 0.270,
        "academic": 0.180,
        "web": 0.100,
        "triz": 0.180,
    },
    "data-structure": {
        "code": 0.225,
        "discourse": 0.135,
        "academic": 0.315,
        "web": 0.100,
        "triz": 0.225,
    },
    "scientific": {
        "code": 0.135,
        "discourse": 0.090,
        "academic": 0.450,
        "web": 0.100,
        "triz": 0.225,
    },
    "financial": {
        "code": 0.180,
        "discourse": 0.270,
        "academic": 0.315,
        "web": 0.100,
        "triz": 0.135,
    },
    "devops": {
        "code": 0.315,
        "discourse": 0.360,
        "academic": 0.090,
        "web": 0.100,
        "triz": 0.135,
    },
    "security": {
        "code": 0.270,
        "discourse": 0.225,
        "academic": 0.270,
        "web": 0.100,
        "triz": 0.135,
    },
    "ai-agents": {
        "code": 0.225,
        "discourse": 0.270,
        "academic": 0.270,
        "web": 0.100,
        "triz": 0.135,
    },
    "methodology": {
        "code": 0.090,
        "discourse": 0.225,
        "academic": 0.360,
        "web": 0.100,
        "triz": 0.225,
    },
    "general": {
        "code": 0.270,
        "discourse": 0.315,
        "academic": 0.180,
        "web": 0.100,
        "triz": 0.135,
    },
}

_MIN_MATCHES = 2
_MIN_CONFIDENCE = 0.6


def _count_matches(topic_lower: str, keywords: list[str]) -> int:
    """Count how many keywords from the list appear in the topic string.

    A keyword must start at a word boundary and may run on into a longer
    word, so stems ("orchestrat") and plurals ("graphs") hit while a
    keyword buried inside another word does not: "trie" in "retrieval",
    "ux" in "linux" and "search" in "research" are not evidence.
    Multi-word keywords (e.g. "dynamic programming") match the same way.
    """
    return sum(1 for kw in keywords if re.search(rf"\b{re.escape(kw)}", topic_lower))


def known_domains() -> list[str]:
    """Return every domain the tables cover, ``general`` included."""
    return sorted(_TRIZ_DEPTH)


def classify(topic: str, domain: str | None = None) -> DomainClassification:
    """Classify *topic* into a research domain.

    With *domain*, the caller has picked the domain (a user override, or a
    session that read the topic and judged the keywords wrong). The result
    takes that domain's depth and channel weights, and ``confidence`` stays
    the keyword reading so the record shows the pick was not the matcher's.

    Raises:
        ValueError: If *domain* is given and is not a known domain.

    Algorithm:
    1. Lowercase the topic and count keyword hits per domain.
    2. Pick the domain with the most hits.
    3. Compute confidence as purity times saturation:
       (best_count / total_hits) * min(1, best_count / _CONFIDENT_MATCHES).
    4. If best_count < _MIN_MATCHES or confidence < _MIN_CONFIDENCE,
       fall back to "general".

    Returns a DomainClassification with domain, triz_depth,
    channel_weights, and confidence.
    """
    if domain is not None and domain not in _TRIZ_DEPTH:
        raise ValueError(
            f"Unknown domain {domain!r}; expected one of {known_domains()}"
        )
    if domain is not None:
        return DomainClassification(
            domain=domain,
            triz_depth=_TRIZ_DEPTH[domain],
            channel_weights=dict(_CHANNEL_WEIGHTS[domain]),
            confidence=classify(topic).confidence,
            candidates=[],
        )

    topic_lower = topic.lower()

    scores: dict[str, int] = {
        domain: _count_matches(topic_lower, keywords)
        for domain, keywords in _DOMAIN_KEYWORDS.items()
    }

    best_domain = max(scores, key=lambda d: scores[d])
    best_count = scores[best_domain]
    total_hits = sum(scores.values())

    # Purity alone rewards thin evidence: two hits in exactly one
    # domain is perfectly pure but weakly supported. Scaling by match
    # count makes confidence rise with evidence rather than with the
    # absence of competing evidence.
    if total_hits == 0:
        confidence = 0.0
    else:
        purity = best_count / total_hits
        saturation = min(1.0, best_count / _CONFIDENT_MATCHES)
        confidence = purity * saturation

    confident = best_count >= _MIN_MATCHES and confidence >= _MIN_CONFIDENCE
    if confident:
        return DomainClassification(
            domain=best_domain,
            triz_depth=_TRIZ_DEPTH[best_domain],
            channel_weights=dict(_CHANNEL_WEIGHTS[best_domain]),
            confidence=confidence,
            candidates=[],
        )

    candidates = sorted(
        (d for d, count in scores.items() if count > 0),
        key=lambda d: (-scores[d], d),
    )
    if not candidates:
        # No signal at all. There is nothing to refine toward, and
        # escalating gibberish to four channels would spend budget on
        # noise, so the cheap plan is correct here.
        return DomainClassification(
            domain="general",
            triz_depth=_TRIZ_DEPTH["general"],
            channel_weights=dict(_CHANNEL_WEIGHTS["general"]),
            confidence=confidence,
            candidates=[],
        )

    # Refine rather than reject. The topic has support across several
    # vocabularies, which is what cross-domain research is for, so the
    # plan takes the deepest candidate's depth and a support-weighted
    # blend of their channel weights. Narrowing coverage because a
    # topic was hard to place is backwards.
    depth = max((_TRIZ_DEPTH[d] for d in candidates), key=lambda d: _DEPTH_RANK[d])
    total = sum(scores[d] for d in candidates)
    blended: dict[str, float] = {}
    for candidate in candidates:
        share = scores[candidate] / total
        for channel, weight in _CHANNEL_WEIGHTS[candidate].items():
            blended[channel] = blended.get(channel, 0.0) + weight * share
    normalizer = sum(blended.values()) or 1.0
    blended = {c: w / normalizer for c, w in blended.items()}

    return DomainClassification(
        domain="general",
        triz_depth=depth,
        channel_weights=blended,
        confidence=confidence,
        candidates=candidates,
    )
