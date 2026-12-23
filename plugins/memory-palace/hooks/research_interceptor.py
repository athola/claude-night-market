#!/usr/bin/env python3
"""Research interceptor hook for PreToolUse web tools (native and MCP)."""

# pyright: reportPossiblyUnboundVariable=false, reportOptionalMemberAccess=false, reportMissingImports=false
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from shared import config as shared_config
from shared.decision_engine import DecisionDeps, DecisionRequest
from shared.decision_engine import make_decision as _make_decision
from shared.formatting import format_cached_entry_context  # noqa: F401 - re-export
from shared.hook_output import (
    IntakeContext,
    build_hook_payload,
    build_response_parts,
    queue_for_intake,
)
from shared.query_classifier import (
    extract_query_intent,  # noqa: F401 - re-export
    is_evergreen,  # noqa: F401 - re-export
    needs_freshness,  # noqa: F401 - re-export
)
from shared.telemetry import emit_telemetry_event
from shared.web_tools import is_web_tool

logger = logging.getLogger(__name__)
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PLUGIN_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# PLUGIN_ROOT is version scoped: hooks run from cache/<marketplace>/
# <plugin>/<version>/, so user data written under it is invisible to
# the next release (issue #661). DATA_ROOT is the version-independent
# root, and equals PLUGIN_ROOT in a source checkout.
#
# The corpus is the capture set the web research handler writes to
# DATA_ROOT/data/staging. The index directory stays on PLUGIN_ROOT: it
# holds shipped, tracked assets (embeddings.yaml, query-templates.yaml)
# plus a keyword index rebuilt from the captures, so losing it to an
# update costs a rebuild, not a capture.
from memory_palace.paths import persistent_root

DATA_ROOT = persistent_root(PLUGIN_ROOT)

_HAS_MEMORY_PALACE = False
# The module whose absence disabled the package, when an import failed.
_MISSING_MODULE: str | None = None
try:
    from memory_palace.corpus._frontmatter import parse_entry_frontmatter
    from memory_palace.corpus.cache_lookup import CacheLookup
    from memory_palace.corpus.keyword_index import is_unreviewed
    from memory_palace.corpus.marginal_value import RedundancyLevel
    from memory_palace.curation import DomainAlignment, IntakeFlagPayload
    from memory_palace.lifecycle.autonomy_state import (
        AutonomyProfile,
        AutonomyStateStore,
    )
    from memory_palace.observability.telemetry import (
        ResearchTelemetryEvent,
        TelemetryLogger,
        resolve_telemetry_path,
    )

    _HAS_MEMORY_PALACE = True
except ImportError as e:
    logger.debug("memory_palace package not available: %s", e)
    _MISSING_MODULE = getattr(e, "name", None)
    from shared.fallback_stubs import (  # type: ignore[assignment]  # conditional stubs for graceful degradation
        AutonomyProfile,
        AutonomyStateStore,
        CacheLookup,
        DomainAlignment,
        IntakeFlagPayload,
        RedundancyLevel,
        ResearchTelemetryEvent,
        TelemetryLogger,
        resolve_telemetry_path,
    )


@dataclass
class CacheInterceptDecision:
    action: str = "proceed"
    context: list[str] = field(default_factory=list)
    cached_entries: list[dict[str, Any]] = field(default_factory=list)
    should_flag_for_intake: bool = False
    freshness_required: bool = False
    evergreen_topic: bool = False
    match_score: float | None = None
    match_strength: str | None = None
    total_matches: int = 0
    novelty_score: float | None = None
    aligned_domains: list[str] = field(default_factory=list)
    delta_reasoning: str | None = None
    intake_payload: IntakeFlagPayload | None = None
    autonomy_level: int = 0
    autonomy_domains: list[str] = field(default_factory=list)


_NOVELTY_BY_REDUNDANCY: dict[Any, float] = {
    RedundancyLevel.EXACT_MATCH: 0.05,
    RedundancyLevel.HIGHLY_REDUNDANT: 0.15,
    RedundancyLevel.PARTIAL_OVERLAP: 0.45,
    RedundancyLevel.NOVEL: 0.9,
}


#: How long a started rebuild suppresses another one. A rebuild of 400
#: captures takes about 5 s, so this only stops a burst of web calls
#: from each starting its own.
_REBUILD_GRACE_SECONDS = 300
_BUILD_SCRIPT = PLUGIN_ROOT / "scripts" / "build_indexes.py"


def _index_is_stale(corpus_dir: Path, index_file: Path) -> bool:
    """Say whether the keyword index misses a change made since it was built.

    A new or deleted capture moves the directory's mtime. Editing one, as
    marking it reviewed does, moves only its own.
    """
    if not index_file.exists():
        return True
    built = index_file.stat().st_mtime
    return any(
        path.stat().st_mtime > built for path in (corpus_dir, *corpus_dir.rglob("*.md"))
    )


def refresh_index_in_background(corpus_dir: Path, index_dir: Path) -> bool:
    """Start a detached rebuild of a stale keyword index; return whether one started.

    The keyword index was only ever built by hand, so the interceptor
    searched an index that did not exist: 0 hits in 3,662 decisions. A
    rebuild costs longer than this hook's 3 s budget, so it runs detached
    and the next web call reads its result.
    """
    index_file = index_dir / "keyword-index.yaml"
    if not _index_is_stale(corpus_dir, index_file):
        return False
    # Under the data root's state/, beside the other per-machine markers,
    # so a source checkout does not grow an untracked file.
    marker = DATA_ROOT / "data" / "state" / "keyword-index-rebuild"
    try:
        if (
            marker.exists()
            and time.time() - marker.stat().st_mtime < _REBUILD_GRACE_SECONDS
        ):
            return False
        marker.parent.mkdir(parents=True, exist_ok=True)
        index_dir.mkdir(parents=True, exist_ok=True)
        marker.touch()
        subprocess.Popen(
            [
                sys.executable,
                str(_BUILD_SCRIPT),
                "--corpus-dir",
                str(corpus_dir),
                "--index-dir",
                str(index_dir),
                "--reviewed-only",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError as e:
        logger.warning("research_interceptor: index rebuild not started: %s", e)
        return False
    return True


def _reviewed_on_disk(corpus_dir: Path, result: dict[str, Any]) -> bool:
    """Check the entry a result names is still a reviewed note inside the corpus.

    The index is built reviewed-only, but an index built another way, or a
    capture whose status changed since, must not slip through: unread web
    text served as cached knowledge is an indirect prompt-injection path.
    """
    file_value = result.get("file")
    if not isinstance(file_value, str):
        return False
    path = (corpus_dir.parent / file_value).resolve()
    if not path.is_relative_to(corpus_dir.resolve()) or not path.is_file():
        return False
    try:
        metadata = parse_entry_frontmatter(path.read_text(encoding="utf-8"))
    except OSError:
        return False
    return not is_unreviewed(metadata)


def search_local_knowledge(query: str, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Search the captured knowledge corpus for matches.

    ``corpus_dir`` resolves against DATA_ROOT, where captures are written.
    It defaulted to ``data/wiki`` under PLUGIN_ROOT, a directory nothing
    created, so every lookup returned nothing.
    """
    corpus_dir_rel = config.get("corpus_dir", "data/staging")
    if not corpus_dir_rel:
        return []
    try:
        corpus_dir = DATA_ROOT / corpus_dir_rel
        if not corpus_dir.is_dir():
            return []
        index_dir = PLUGIN_ROOT / config.get("indexes_dir", "data/indexes")
        refresh_index_in_background(corpus_dir, index_dir)
        provider = config.get("embedding_provider", "none")
        lookup = CacheLookup(
            str(corpus_dir), str(index_dir), embedding_provider=provider
        )
        results = lookup.search(query, mode="unified", min_score=0.0)
        return [r for r in results if _reviewed_on_disk(corpus_dir, r)]
    except Exception as e:
        logger.warning("research_interceptor: Failed to search local knowledge: %s", e)
        return []


def make_decision(
    query: str,
    results: list[dict[str, Any]],
    mode: str,
    config: dict[str, Any] | None = None,
    autonomy_profile: AutonomyProfile | None = None,
) -> CacheInterceptDecision:
    """Make decision based on cache results and mode."""
    # _make_decision is declared `-> Any` (it injects the decision type at call
    # time). Pin the result to the real return type before handing it back.
    decision: CacheInterceptDecision = _make_decision(
        DecisionRequest(
            query=query,
            results=results,
            mode=mode,
            config=config,
            autonomy_profile=autonomy_profile,
        ),
        DecisionDeps(
            CacheInterceptDecision=CacheInterceptDecision,
            AutonomyProfile=AutonomyProfile,
            DomainAlignment=DomainAlignment,
            IntakeFlagPayload=IntakeFlagPayload,
            RedundancyLevel=RedundancyLevel,
            novelty_by_redundancy=_NOVELTY_BY_REDUNDANCY,
        ),
    )
    return decision


@dataclass(frozen=True)
class TelemetryContext:
    """Per-request fields for a research telemetry event."""

    query_id: str
    query: str
    tool_name: str
    mode: str
    decision: CacheInterceptDecision
    results: list[dict[str, Any]]
    latency_ms: int


def _load_autonomy(
    config: dict[str, Any],
    feature_flags: dict[str, Any],
) -> tuple[AutonomyStateStore | None, AutonomyProfile | None]:
    """Load the autonomy store and profile (best-effort).

    Returns ``(None, None)`` when the autonomy feature is disabled or the
    profile cannot be built, leaving governance off without failing the hook.
    """
    if not feature_flags.get("autonomy", True):
        return None, None
    try:
        store = AutonomyStateStore(plugin_root=DATA_ROOT)
        profile = store.build_profile(config_level=config.get("autonomy_level"))
    except Exception as e:
        logger.warning(
            "research_interceptor: Failed to load autonomy profile; "
            "autonomy governance disabled: %s",
            e,
        )
        return None, None
    return store, profile


def _report_missing_pyyaml_once() -> None:
    """Say once that the interceptor is off because PyYAML is missing.

    It exited 0 with a debug log, so cache lookups stopped and nobody knew.
    A marker under the data root keeps this from repeating every call.
    """
    if _MISSING_MODULE != "yaml":
        return
    marker = DATA_ROOT / ".interceptor-no-pyyaml-reported"
    if marker.exists():
        return
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError:
        return  # unrecorded means it would repeat; stay quiet instead
    message = (
        "memory-palace: the research cache interceptor is off because PyYAML "
        f"is not installed for {sys.executable}. Install it to enable cache "
        f"lookups: {sys.executable} -m pip install --user pyyaml"
    )
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "additionalContext": message,
                }
            }
        )
    )


def main() -> None:
    """Intercept research requests through the hook."""
    try:
        payload: dict[str, Any] = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        logger.warning("research_interceptor: Failed to parse payload: %s", e)
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input", {})
    if not is_web_tool(tool_name):
        sys.exit(0)
    if not _HAS_MEMORY_PALACE:
        _report_missing_pyyaml_once()
        sys.exit(0)

    config = shared_config.get_config()
    if not config.get("enabled", True):
        sys.exit(0)
    feature_flags = dict(config.get("feature_flags") or {})
    if not feature_flags.get("cache_intercept", True):
        sys.exit(0)

    # Load autonomy profile (best-effort)
    autonomy_store, autonomy_profile = _load_autonomy(config, feature_flags)

    telemetry_logger: TelemetryLogger | None = None
    telemetry_config = config.get("telemetry", {})
    if telemetry_config.get("enabled", True):
        telemetry_logger = TelemetryLogger(
            resolve_telemetry_path(DATA_ROOT, telemetry_config)
        )

    mode = config.get("research_mode", "cache_first")
    if mode == "web_only":
        sys.exit(0)
    query = extract_query_intent(tool_name, tool_input)
    if not query or len(query) < 3:
        sys.exit(0)

    query_id = uuid.uuid4().hex
    search_started = time.perf_counter()
    results = search_local_knowledge(query, config)
    decision = make_decision(
        query, results, mode, config=config, autonomy_profile=autonomy_profile
    )
    latency_ms = int((time.perf_counter() - search_started) * 1000)

    # Record autonomy decision (best-effort)
    if autonomy_store is not None:
        try:
            autonomy_store.record_decision(
                auto_approved=not decision.should_flag_for_intake,
                flagged=decision.should_flag_for_intake,
                blocked=decision.action == "block",
                domains=decision.autonomy_domains or decision.aligned_domains,
            )
        except Exception as e:
            logger.warning("research_interceptor: Failed to record decision: %s", e)

    response_parts = build_response_parts(decision, format_cached_entry_context)
    hook_payload = build_hook_payload(decision, response_parts)
    if hook_payload:
        print(json.dumps(hook_payload))

    emit_telemetry_event(
        telemetry_logger,
        TelemetryContext(
            query_id=query_id,
            query=query,
            tool_name=tool_name,
            mode=mode,
            decision=decision,
            results=results,
            latency_ms=latency_ms,
        ),
        research_telemetry_event_cls=ResearchTelemetryEvent,
    )
    queue_for_intake(
        DATA_ROOT,
        decision,
        IntakeContext(
            query_id=query_id,
            tool_name=tool_name,
            query=query,
            tool_input=tool_input,
        ),
    )
    sys.exit(0)


if __name__ == "__main__":
    main()
