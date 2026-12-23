#!/usr/bin/env python3
"""Session lifecycle hook for memory-palace.

Records a summary of the current Claude Code session to persistent storage
when the session ends (Stop event).  Designed to stay well under the 2-second
timeout budget: it reads a small JSON payload, constructs a SessionRecord, and
writes one JSON file plus a lightweight index update.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# ---------------------------------------------------------------------------
# Path setup: add the plugin src/ directory so we can import memory_palace.
# Hooks run as standalone scripts and the package is not on sys.path.
# ---------------------------------------------------------------------------
PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = PLUGIN_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

# PLUGIN_ROOT is version scoped: hooks run from cache/<marketplace>/
# <plugin>/<version>/, so user data written under it is invisible to
# the next release (issue #661). DATA_ROOT is the version-independent
# root, and equals PLUGIN_ROOT in a source checkout.
import contextlib

from memory_palace.paths import persistent_root
from shared.text_utils import SECRET_PATTERN

DATA_ROOT = persistent_root(PLUGIN_ROOT)

_HAS_SESSION_HISTORY = False
try:
    from memory_palace.session_history import (
        SessionHistoryManager,
        SessionRecord,
        SessionUnit,
        merge_handoff_units,
    )

    _HAS_SESSION_HISTORY = True
except ImportError as _import_err:
    logging.getLogger(__name__).debug(
        "session_lifecycle: memory_palace.session_history not available: %s",
        _import_err,
    )

# ---------------------------------------------------------------------------
# Graph wiring helpers (Issue #393): never raise
# ---------------------------------------------------------------------------

_CROSS_PALACE_TOOLS = {"WebFetch", "WebSearch", "Read", "Edit"}


def _try_record_journey_completion(
    palaces_dir: Path,
    session_id: str,
    tools_used: list,
) -> None:
    """Record journey completion and run link prediction. Never raises.

    Detects cross-palace navigation by checking whether the session used
    web-intake or read tools, then records a journey via JourneyTracker
    and runs predict_links once.
    """
    try:
        from memory_palace.journey_tracker import (
            JourneyTracker,  # noqa: PLC0415 - deferred import inside try/except for graceful degradation
        )
        from memory_palace.knowledge_graph import (
            KnowledgeGraph,  # noqa: PLC0415 - deferred import inside try/except for graceful degradation
        )

        db_path = palaces_dir / "knowledge_graph.db"
        if not db_path.exists():
            return

        used_set = set(tools_used or [])
        if not used_set.intersection(_CROSS_PALACE_TOOLS):
            return  # No cross-palace navigation detected

        graph = KnowledgeGraph(str(db_path))
        try:
            tracker = JourneyTracker(graph)
            journey_id = tracker.start_journey(
                entity_id=f"session_{session_id[:16]}",
                trigger="session_stop",
            )
            tracker.complete_journey(journey_id, outcome="completed")

            # Link prediction needs networkx, which the stdlib-only hook
            # environment lacks. The journey above is recorded either way.
            try:
                from memory_palace.graph_analyzer import (
                    PalaceGraphAnalyzer,  # noqa: PLC0415 - optional, needs networkx
                )
            except ImportError:
                return
            analyzer = PalaceGraphAnalyzer(graph)
            suggestions = analyzer.predict_links(top_n=5)
            if suggestions:
                sys.stderr.write(
                    f"session_lifecycle: link predictions: {suggestions[:3]}\n"
                )
        finally:
            graph.close()
    except Exception as exc:  # noqa: BLE001 - hooks must never crash. Log and continue
        logger.debug("session_lifecycle: graph wiring skipped: %s", exc)


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _derive_session_id(payload: dict) -> str:
    """Generate a stable, filesystem-safe session ID.

    Combines available environment variables with payload data so that the
    same invocation context always produces the same ID.  The result is a
    date-prefixed hex digest safe to use as a filename.
    """
    seed_parts = [
        os.environ.get("CLAUDE_SESSION_ID", ""),
        os.environ.get("TERM_SESSION_ID", ""),
        os.environ.get("TMUX", ""),
        os.getcwd(),
        str(payload.get("session_id", "")),
    ]
    seed = "|".join(part for part in seed_parts if part)
    if not seed:
        seed = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(seed.encode()).hexdigest()[:12]
    date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{date_prefix}-{digest}"


def _safe_float(value: object, default: float = 0.0) -> float:
    """Convert value to float, returning default on failure."""
    if not isinstance(value, (int, float, str)):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


_STAGING_PATH = DATA_ROOT / "data" / "state" / "handoff_units.json"


def _read_staged_units(path: Path) -> list[dict] | None:
    """Read the staging file written by session-handoff.

    The Stop payload carries no transcript content and the hook has no
    model, so units cannot be extracted here. The skill stages them and this
    reads them. Returns None when the file cannot be used, which tells the
    caller not to discard it: an unreadable claim stays for a later Stop,
    and one that does not parse is moved to ``*.corrupt`` with a warning
    so the hand-written units can be repaired instead of lost.

    The file is left in place: the caller removes it with
    ``_discard_staged_units`` only after the units are saved, so a failed
    write does not consume them.
    """
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        logger.warning("session_lifecycle: cannot read %s: %s", path, exc)
        return None
    except json.JSONDecodeError as exc:
        corrupt = path.with_name(f"{path.name}.corrupt")
        try:
            os.replace(path, corrupt)
        except OSError as move_exc:
            logger.warning(
                "session_lifecycle: %s does not parse (%s) and cannot be moved"
                " aside: %s",
                path,
                exc,
                move_exc,
            )
            return None
        logger.warning(
            "session_lifecycle: %s does not parse (%s); kept as %s",
            path,
            exc,
            corrupt,
        )
        return None
    units = raw.get("units") if isinstance(raw, dict) else raw
    return [u for u in (units or []) if isinstance(u, dict)]


# Far past the 2s Stop timeout in hooks.json: a claim this old belongs to a
# Stop that was killed, even if its pid has since been reused.
_STALE_CLAIM_NS = 10 * 60 * 10**9

# Claims pile up while record writes keep failing, and every later Stop
# re-read all of them inside its 2s budget. Oldest first, a batch per Stop.
_MAX_CLAIMS_PER_STOP = 8


def _pid_is_running(pid: int) -> bool:
    """Probe with signal 0, which checks existence without delivering."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _claim_is_ours(claim: Path, now_ns: int) -> bool:
    """Whether this Stop may record a claim file.

    A claim made by this process is ours. So is one whose Stop can no
    longer record it: its process has exited, or it is older than any Stop
    runs. A fresh claim from another live pid belongs to a concurrent Stop
    that has not recorded it yet.
    """
    parts = claim.name.split(".")
    try:
        made_ns, pid = int(parts[-3]), int(parts[-2])
    except (IndexError, ValueError):
        return False
    if pid == os.getpid():
        return True
    if now_ns - made_ns > _STALE_CLAIM_NS:
        return True
    return pid > 0 and not _pid_is_running(pid)


def _claim_staged_units(path: Path) -> list[Path]:
    """Move the staging file aside and return the claims this Stop records.

    The skill may stage more units while this Stop runs. Renaming first
    sends those writes to a fresh staging file instead of one this hook is
    about to delete. Claims left by an earlier Stop whose record write
    failed are returned too, so their units are not stranded.
    """
    now_ns = time.time_ns()
    claim = path.with_name(f"{path.name}.{now_ns}.{os.getpid()}.claim")
    try:
        os.rename(path, claim)
    except FileNotFoundError:
        pass  # nothing staged since the last Stop
    except OSError as exc:
        # The session record matters more than this turn's staged units,
        # which stay in place for a later Stop.
        logger.warning("session_lifecycle: cannot claim %s: %s", path, exc)
    ours = sorted(
        c for c in path.parent.glob(f"{path.name}.*.claim") if _claim_is_ours(c, now_ns)
    )
    return ours[:_MAX_CLAIMS_PER_STOP]


def _discard_staged_units(path: Path) -> None:
    """Remove the staging file once its units are recorded."""
    with contextlib.suppress(OSError):
        path.unlink()


def _coerce_units(raw: list[dict]) -> list[SessionUnit]:
    """Validate staged dicts into units, dropping any the schema rejects.

    This is the single ingress boundary for the type vocabulary. Every
    downstream reader may assume the type is valid.
    """
    units: list[SessionUnit] = []
    for item in raw:
        try:
            units.append(SessionUnit.from_dict(item))
        except TypeError as exc:
            logger.warning("session_lifecycle: dropping invalid unit: %s", exc)
    _fingerprint_dependencies(units)
    return units


def _fingerprint_dependencies(units: list[SessionUnit]) -> None:
    """Record a content digest for each declared dependency.

    The writer names the files a claim depends on, and the machine records
    what they contained. Splitting it this way keeps the model out of
    hashing and keeps the hook out of judging relevance.
    """
    try:
        from memory_palace.corpus.staleness_signals import capture_digests
    except ImportError:
        return
    # The process cwd follows any cd the session ran; the project root does not.
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    for unit in units:
        if unit.files and not unit.file_digests:
            unit.file_digests = capture_digests(unit.files, root=root)


def _derive_topics(units: list[SessionUnit]) -> list[str]:
    """Thread labels, deduplicated, in first-seen order."""
    return list(dict.fromkeys(u.thread for u in units))


def _derive_key_decisions(units: list[SessionUnit]) -> list[str]:
    """Return the state text of every unit typed as a decision."""
    return [u.state for u in units if u.type == "decision"]


#: Tools whose ``file_path`` input is a file the session changed.
_EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})
_SUMMARY_CHARS = 200


def _first_prompt(content: object) -> str:
    """Return typed prompt text, or "" for harness-injected content."""
    if isinstance(content, list):
        content = " ".join(
            str(block.get("text", ""))
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    if not isinstance(content, str):
        return ""
    text = content.strip()
    return "" if text.startswith("<") else text


def _record_tool_uses(
    content: list,
    tools: dict[str, None],
    skills: dict[str, None],
    files: dict[str, None],
) -> int:
    """Add one assistant message's tool calls to the sets; return how many."""
    count = 0
    for block in content:
        if not isinstance(block, dict) or block.get("type") != "tool_use":
            continue
        name = block.get("name")
        if not isinstance(name, str):
            continue
        count += 1
        tools[name] = None
        tool_input = block.get("input") or {}
        if not isinstance(tool_input, dict):
            continue
        if name == "Skill" and isinstance(tool_input.get("skill"), str):
            skills[tool_input["skill"]] = None
        path = tool_input.get("file_path") or tool_input.get("notebook_path")
        if name in _EDIT_TOOLS and isinstance(path, str):
            files[path] = None
    return count


_SCAN_CACHE_DIR = DATA_ROOT / "data" / "state" / "transcript_scans"
# A scan is resumable for as long as its session might still stop again.
_SCAN_CACHE_MAX_AGE_S = 14 * 24 * 3600


def _parse_record(line: str) -> dict | None:
    """One transcript line as a user or assistant record, else None."""
    # Only user and assistant records carry facts. The substring test
    # skips the rest without parsing a long transcript.
    if '"user"' not in line and '"assistant"' not in line:
        return None
    try:
        record = json.loads(line)
    except ValueError:
        return None
    return record if isinstance(record, dict) else None


def _empty_scan() -> dict:
    return {
        "offset": 0,
        "tools": {},
        "skills": {},
        "files": {},
        "tool_uses": 0,
        "first_ts": "",
        "last_ts": "",
        "summary": "",
    }


# The ordered-set fields of a scan: dicts in memory, lists on disk.
_SCAN_SETS = ("tools", "skills", "files")


def _fold_line(scan: dict, line: str) -> None:
    """Add what one transcript line records to *scan*, in place."""
    record = _parse_record(line)
    if record is None:
        return
    stamp = record.get("timestamp")
    if isinstance(stamp, str) and stamp:
        scan["first_ts"] = scan["first_ts"] or stamp
        scan["last_ts"] = stamp
    content = (record.get("message") or {}).get("content")
    kind = record.get("type")
    if (
        kind == "user"
        and not scan["summary"]
        and not record.get("isMeta")
        and not record.get("isCompactSummary")
    ):
        # Redacted like the research queue: the record outlives the
        # session on disk.
        scan["summary"] = SECRET_PATTERN.sub("[redacted]", _first_prompt(content))[
            :_SUMMARY_CHARS
        ]
    if kind != "assistant" or not isinstance(content, list):
        return
    scan["tool_uses"] += _record_tool_uses(
        content, scan["tools"], scan["skills"], scan["files"]
    )


def _scan_cache_path(transcript_path: str) -> Path:
    digest = hashlib.sha256(transcript_path.encode("utf-8")).hexdigest()[:32]
    return _SCAN_CACHE_DIR / f"{digest}.json"


def _load_scan(cache: Path, identity: list[int], size: int) -> dict:
    """Return the saved scan of this same file, or an empty one.

    A transcript only grows. A different inode, or a file shorter than
    the saved offset, means it was replaced, so the scan starts over.
    """
    try:
        saved = json.loads(cache.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return _empty_scan()
    if (
        not isinstance(saved, dict)
        or saved.get("identity") != identity
        or not isinstance(saved.get("offset"), int)
        or saved["offset"] > size
        or set(_empty_scan()) - set(saved)
    ):
        return _empty_scan()
    for key in _SCAN_SETS:
        saved[key] = dict.fromkeys(saved[key])
    return saved


def _save_scan(cache: Path, scan: dict, identity: list[int]) -> None:
    """Best effort: a scan that cannot be saved is redone next Stop."""
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        on_disk = {**scan, **{key: list(scan[key]) for key in _SCAN_SETS}}
        tmp.write_text(json.dumps({**on_disk, "identity": identity}), encoding="utf-8")
        os.replace(tmp, cache)
        cutoff = time.time() - _SCAN_CACHE_MAX_AGE_S
        for old in cache.parent.glob("*.json"):
            if old.stat().st_mtime < cutoff:
                old.unlink()
    except OSError as exc:
        logging.debug("session_lifecycle: transcript scan not saved: %s", exc)


def _transcript_facts(transcript_path: str) -> dict:
    """Read what the session did from its transcript.

    The Stop payload carries ``session_id``, ``transcript_path``, ``cwd``
    and ``stop_hook_active``: none of the ``stats``, ``tools_used``,
    ``files_modified`` or ``transcript_summary`` fields this hook was
    written to read. So all 246 recorded sessions were empty. The
    transcript holds the facts, and is the only source of them.

    Stop fires every turn, so the scan resumes from the byte offset the
    last one reached and reads only the lines appended since. A final
    line without its newline may still be being written: it is counted
    in the answer but not in the saved scan.

    Returns an empty dict for a transcript that cannot be read.
    """
    cache = _scan_cache_path(transcript_path)
    try:
        with open(transcript_path, "rb") as handle:
            stat = os.fstat(handle.fileno())
            identity = [stat.st_dev, stat.st_ino]
            scan = _load_scan(cache, identity, stat.st_size)
            handle.seek(scan["offset"])
            partial = b""
            for raw in handle:
                if not raw.endswith(b"\n"):
                    partial = raw
                    break
                scan["offset"] += len(raw)
                _fold_line(scan, raw.decode("utf-8", errors="replace"))
    except OSError:
        return {}
    _save_scan(cache, scan, identity)
    if partial:
        scan = {**scan, **{key: dict(scan[key]) for key in _SCAN_SETS}}
        _fold_line(scan, partial.decode("utf-8", errors="replace"))
    return {
        "tools_used": list(scan["tools"]),
        "skills_used": list(scan["skills"]),
        "files_modified": list(scan["files"]),
        "tool_use_count": scan["tool_uses"],
        "started_at": scan["first_ts"],
        "last_at": scan["last_ts"],
        "summary": scan["summary"],
    }


def _duration_seconds(started_at: str, ended_at: str) -> float:
    """Seconds between two ISO stamps, 0.0 when either does not parse."""
    try:
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(ended_at.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    # A naive stamp is UTC. Subtracting a naive from an aware datetime raises.
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)
    return max((end - start).total_seconds(), 0.0)


def _build_record(payload: dict) -> SessionRecord:
    """Construct a SessionRecord from a Stop hook payload.

    The Stop event payload may contain:
    - session_id (str, optional)
    - stop_reason (str): "end_turn", "max_tokens", "stop_sequence"
    - stats (dict, optional): tool_uses, duration_ms, context_tokens_used, etc.
    - tools_used (list[str], optional)
    - files_modified (list[str], optional)
    - transcript_summary (str, optional)

    Fields absent from the payload receive sensible defaults.
    """
    stats: dict = payload.get("stats") or {}
    facts = _transcript_facts(str(payload.get("transcript_path") or ""))

    session_id: str = str(payload.get("session_id") or _derive_session_id(payload))
    started_at: str = str(
        payload.get("started_at")
        or facts.get("started_at")
        or datetime.now(timezone.utc).isoformat()
    )
    ended_at: str = datetime.now(timezone.utc).isoformat()

    duration_ms = _safe_float(stats.get("duration_ms", 0))
    duration_seconds = duration_ms / 1000.0
    if not duration_seconds and facts.get("started_at") and facts.get("last_at"):
        duration_seconds = _duration_seconds(facts["started_at"], facts["last_at"])

    # Derive outcome from stop_reason
    stop_reason: str = str(payload.get("stop_reason", "") or "")
    if stop_reason == "max_tokens":
        outcome = "interrupted"
    elif stop_reason in ("end_turn", "stop_sequence"):
        outcome = "completed"
    else:
        outcome = stop_reason or "completed"

    # Context usage as a fraction from 0.0 to 1.0
    context_tokens = _safe_float(stats.get("context_tokens_used", 0))
    context_limit = _safe_float(stats.get("context_window_size", 0))
    context_peak = (
        min(context_tokens / context_limit, 1.0) if context_limit > 0 else 0.0
    )

    tools_used: list[str] = list(
        payload.get("tools_used") or facts.get("tools_used") or []
    )
    files_modified: list[str] = list(
        payload.get("files_modified") or facts.get("files_modified") or []
    )
    summary: str = str(payload.get("transcript_summary") or facts.get("summary") or "")
    tool_use_count = int(_safe_float(stats.get("tool_uses", 0))) or int(
        facts.get("tool_use_count", 0)
    )

    return SessionRecord(
        session_id=session_id,
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration_seconds,
        summary=summary,
        topics=[],
        skills_used=list(facts.get("skills_used") or []),
        tools_used=tools_used,
        files_modified=files_modified,
        key_decisions=[],
        outcome=outcome,
        context_usage_peak=context_peak,
        continuation_count=0,
        parent_session_id=None,
        tags=[],
        metadata={
            "stop_reason": stop_reason,
            "tool_use_count": tool_use_count,
        },
    )


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Record session summary on Stop event."""
    if not _HAS_SESSION_HISTORY:
        sys.exit(0)

    try:
        payload: dict = json.load(sys.stdin)
    except json.JSONDecodeError as exc:
        logger.warning("session_lifecycle: Failed to parse Stop payload: %s", exc)
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)

    # Only process Stop events (empty hook_event_name means Claude Code
    # invoked the hook directly for the Stop event without setting the field)
    hook_event = str(
        payload.get("hook_event_name") or payload.get("hookEventName") or ""
    )
    if hook_event and hook_event != "Stop":
        sys.exit(0)

    tools_used: list[str] = []
    try:
        record = _build_record(payload)
        tools_used = list(record.tools_used)
        mgr = SessionHistoryManager(data_dir=DATA_ROOT / "data")
        # Stop fires repeatedly and record_session overwrites by session_id,
        # so units must be merged forward or the next turn erases them.
        previous = mgr.get_session(record.session_id)
        if previous is not None and not payload.get("started_at"):
            # The Stop payload has no start time, so a later turn would
            # otherwise restamp the session as starting now.
            record.started_at = previous.started_at
        claims = _claim_staged_units(_STAGING_PATH)
        readable: list[Path] = []
        raw_units: list[dict] = []
        for claim in claims:
            claim_units = _read_staged_units(claim)
            if claim_units is not None:
                readable.append(claim)
                raw_units.extend(claim_units)
        staged = _coerce_units(raw_units)
        record.handoff_units = merge_handoff_units(
            list(previous.handoff_units) if previous else [], staged
        )
        if record.handoff_units:
            record.topics = _derive_topics(record.handoff_units)
            record.key_decisions = _derive_key_decisions(record.handoff_units)
        mgr.record_session(record)
        for claim in readable:
            _discard_staged_units(claim)
    except Exception as exc:
        # Non-critical: never block the session from ending
        logger.warning("session_lifecycle: Failed to record session: %s", exc)

    # Graph wiring: record journey completion if cross-palace navigation occurred
    _try_record_journey_completion(
        palaces_dir=DATA_ROOT / "data" / "palaces",
        session_id=str(payload.get("session_id", "")),
        # From the record: the Stop payload never carries a tool list.
        tools_used=tools_used,
    )

    sys.exit(0)


if __name__ == "__main__":
    main()
