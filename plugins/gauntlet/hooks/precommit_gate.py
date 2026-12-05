"""Pre-commit gate hook for the gauntlet plugin.

Reads hook input from stdin (JSON), checks for a pass token, and either
steps aside for the commit or denies it with a challenge prompt.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

# Taken before the gauntlet imports, which cost a measurable share of the
# hook's 2s cap on their own.
_HOOK_START = time.monotonic()

# Allow importing gauntlet modules when run as a hook script.
_src_path = Path(__file__).parent.parent / "src"
if str(_src_path) not in sys.path:
    sys.path.insert(0, str(_src_path))

from _gauntlet_config import load_config

from gauntlet._vendored_leyline_shell_command import git_commit_spans, is_git_commit
from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.progress import ProgressTracker

# gauntlet.challenges uses a registered VariationProvider for problem
# variation. The default provider lazy-imports `anthropic`, so this hook
# stays a clean no-op for every non-`git commit` Bash invocation and
# survives missing optional deps. Skills running with an LLM in-loop can
# call set_variation_provider() to short-circuit through the parent LLM
# instead of round-tripping to the Anthropic API. That integration is
# tracked in the issue queue and not wired in this branch.

# Graph-aware analysis (optional: degrade gracefully)
try:
    __import__("gauntlet.blast_radius")
    __import__("gauntlet.graph")
    _GRAPH_AVAILABLE = True
except ImportError:
    _GRAPH_AVAILABLE = False

# ---------------------------------------------------------------------------
# Pass-token helpers
# ---------------------------------------------------------------------------

_TOKEN_FILENAME = "pass_token.json"  # nosec B105 - filename, not a password
_SECONDS_PER_HOUR = 3600


def write_pass_token(
    gauntlet_dir: Path, staged_hash: str, ttl_seconds: int = 300
) -> None:
    """Write a one-time pass token to state/pass_token.json."""
    state_dir = gauntlet_dir / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    issued_at = datetime.datetime.now(datetime.timezone.utc)
    expires_at = issued_at + datetime.timedelta(seconds=ttl_seconds)
    token = {
        "staged_hash": staged_hash,
        "issued_at": issued_at.isoformat(),
        "expires_at": expires_at.isoformat(),
    }
    (state_dir / _TOKEN_FILENAME).write_text(json.dumps(token))


def check_pass_token(gauntlet_dir: Path, staged_hash: str) -> bool:
    """Return True if a valid token exists for *staged_hash*, then delete it.

    A token is valid when:
    - The file exists.
    - The stored hash matches *staged_hash*.
    - The token was not stamped ahead of now (a backward clock jump).
    - The token has not expired.

    The token is deleted on a successful check (one-time use).
    """
    token_path = gauntlet_dir / "state" / _TOKEN_FILENAME
    if not token_path.exists():
        return False

    try:
        data = json.loads(token_path.read_text())
    except (json.JSONDecodeError, OSError):
        return False

    if not isinstance(data, dict) or data.get("staged_hash") != staged_hash:
        return False

    expires_at = _aware_time(data.get("expires_at"))
    issued_at = _aware_time(data.get("issued_at"))
    if expires_at is None or issued_at is None:
        return False

    now = datetime.datetime.now(datetime.timezone.utc)
    # A token stamped ahead of now means the wall clock moved backward
    # since it was written. Honoring it would stretch the pass window
    # past the TTL the gate intended, so reject the anomaly instead.
    if now < issued_at:
        token_path.unlink(missing_ok=True)
        return False

    if now >= expires_at:
        token_path.unlink(missing_ok=True)
        return False

    # Valid: consume the token.
    token_path.unlink(missing_ok=True)
    return True


# ---------------------------------------------------------------------------
# Challenge generation
# ---------------------------------------------------------------------------


def generate_challenge_for_files(
    gauntlet_dir: Path, files: list[str], developer_id: str
) -> Any | None:
    """Generate a challenge for *files* using the developer's progress.

    Returns a Challenge object, or None if no knowledge entries match
    (or if optional dependencies for challenge generation are missing).
    """
    try:
        from gauntlet.challenges import generate_challenge, select_challenge_type
    except ImportError as exc:
        # Graceful degradation: hook stays a no-op if optional deps
        # (anthropic) or the challenges module itself fail to import.
        # Surface the cause behind GAUNTLET_DEBUG so silent regressions
        # in gauntlet.challenges (vs. missing optional dep) are debuggable.
        if os.environ.get("GAUNTLET_DEBUG"):
            print(
                f"[gauntlet] precommit_gate: skipping challenge "
                f"(gauntlet.challenges unimportable: {exc})",
                file=sys.stderr,
            )
        return None

    store = KnowledgeStore(gauntlet_dir)
    entries = store.query(files=files)
    if not entries:
        return None

    tracker = ProgressTracker(gauntlet_dir)
    progress = tracker.get_or_create(developer_id)
    entry = tracker.select_entry(progress, entries)
    challenge_type = select_challenge_type(progress)
    return generate_challenge(entry, challenge_type)


# ---------------------------------------------------------------------------
# Internal helpers (patchable in tests)
# ---------------------------------------------------------------------------


# hooks.json caps this hook at 2s, and a killed hook returns no deny,
# which releases the gate as surely as a traceback does. A cap per git
# call was not enough: the gate makes four or more in sequence. Every
# call shares one deadline, leaving the rest of the 2s for start-up and
# for writing the decision.
_GIT_TIMEOUT_SECONDS = 1
_RUN_BUDGET_SECONDS = 1.5

# Time kept back for the calls the gate decision needs (staged files and
# the developer id). The advisory blast radius gets only what is left.
_DECISION_RESERVE_SECONDS = 0.5


def _new_deadline() -> float:
    return time.monotonic() + _RUN_BUDGET_SECONDS


def _run_git(
    argv: list[str], deadline: float | None
) -> subprocess.CompletedProcess[str]:
    """Run one git call inside the shared deadline; raise TimeoutExpired past it."""
    left = (deadline if deadline is not None else _new_deadline()) - time.monotonic()
    if left <= 0:
        raise subprocess.TimeoutExpired(argv, 0)
    return subprocess.run(
        argv,
        capture_output=True,
        text=True,
        check=True,
        timeout=min(left, _GIT_TIMEOUT_SECONDS),
    )


# CalledProcessError alone was not enough. FileNotFoundError fires
# whenever git is absent from the hook's PATH, and needs no malformed
# input at all.
_GIT_FAILURES = (
    subprocess.CalledProcessError,
    subprocess.TimeoutExpired,
    FileNotFoundError,
    OSError,
)


def _get_gauntlet_dir() -> Path | None:
    """Return the .gauntlet directory for the current working directory."""
    cwd = Path(os.getcwd())
    candidate = cwd / ".gauntlet"
    if candidate.is_dir():
        return candidate
    return None


def _get_staged_hash(deadline: float | None = None) -> str:
    """Return a hash of the currently staged tree, '' when git cannot say.

    ``git ls-files --stage`` lists each staged blob id, so restaging
    different content in the same files changes the hash. Hashing the
    file names let a token earned for one change pass another. It is a
    read-only call: ``git write-tree`` takes .git/index.lock, and a call
    killed at the deadline could leave that lock and break the commit.
    """
    try:
        result = _run_git(["git", "ls-files", "--stage"], deadline)
        return hash_stage_listing(result.stdout)
    except _GIT_FAILURES:
        return ""


def hash_stage_listing(listing: str) -> str:
    """Hash ``git ls-files --stage`` output; git_index_recheck hashes the same way."""
    return hashlib.sha256(listing.strip().encode()).hexdigest()[:12]


_GATED_INDEX_FILENAME = "gated_index.json"


def record_gated_index(gauntlet_dir: Path, staged_hash: str) -> None:
    """Record the index this gate let a commit through; git_index_recheck reads it.

    An empty hash means git did not answer. Recorded, it would make the
    recheck refuse the commit and blame a git add that never happened.
    """
    if not staged_hash:
        raise ValueError("refusing to record an empty index hash")
    state_dir = gauntlet_dir / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    record = {"staged_hash": staged_hash}
    (state_dir / _GATED_INDEX_FILENAME).write_text(json.dumps(record))


def consume_gated_index(gauntlet_dir: Path) -> str | None:
    """Read and remove the gate's record: its hash, "" if corrupt, None if absent.

    Consumed on read, so a record left by a commit that never ran cannot
    approve a later one.
    """
    record_path = gauntlet_dir / "state" / _GATED_INDEX_FILENAME
    if not record_path.exists():
        return None
    try:
        record = json.loads(record_path.read_text())
    except (json.JSONDecodeError, OSError):
        record = None
    record_path.unlink(missing_ok=True)
    staged_hash = record.get("staged_hash") if isinstance(record, dict) else None
    return staged_hash if isinstance(staged_hash, str) else ""


def _get_developer_id(deadline: float | None = None) -> str:
    """Return the git user email, falling back to 'unknown'."""
    try:
        result = _run_git(["git", "config", "user.email"], deadline)
        return result.stdout.strip() or "unknown"
    except _GIT_FAILURES:
        return "unknown"


def _aware_time(stamp: object) -> datetime.datetime | None:
    """Parse a token timestamp, None unless it is an aware ISO string.

    write_pass_token writes aware strings. A hand-edited token with a null
    or naive time raised TypeError, and run_gate denied every commit.
    """
    if not isinstance(stamp, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


_MODES = ("off", "gate", "nudge")


def _precommit_mode(config: dict[str, Any]) -> str:
    """Read the user's ``precommit.mode`` as one of the three names.

    YAML 1.1 reads a bare ``off`` as False, which matched no branch and
    denied. An empty ``precommit:`` is None, and ``.get`` on it raised.
    """
    block = config.get("precommit")
    mode = block.get("mode", "gate") if isinstance(block, dict) else "gate"
    if mode is False:
        return "off"
    if mode in _MODES:
        return mode
    print(
        f"warning: unknown gauntlet precommit.mode {mode!r}; using 'gate'",
        file=sys.stderr,
    )
    return "gate"


def _load_config(gauntlet_dir: Path) -> dict[str, Any]:
    """Load config.yaml (preferred) or config.json; unreadable reads as defaults."""
    return load_config(gauntlet_dir) or {}


def _get_staged_files(deadline: float | None = None) -> list[str] | None:
    """Return a list of staged file paths, or None on git failure.

    ``gauntlet.incremental`` keeps its own copy, and both copies are
    deliberate. The gate must tell a git failure (None, deny) from an empty
    commit, while the graph's fallback wants an empty list. The gate runs
    under a one-second git budget, and importing ``incremental`` would
    add its graph and parser modules, about 60 ms, to every call.
    """
    try:
        result = _run_git(["git", "diff", "--cached", "--name-only"], deadline)
        return [f for f in result.stdout.strip().splitlines() if f]
    except _GIT_FAILURES:
        return None


# ---------------------------------------------------------------------------
# Graph-aware blast radius check
# ---------------------------------------------------------------------------


def _graph_staleness_warning(
    gauntlet_dir: Path,
    default_threshold_hours: float = 24.0,
) -> str | None:
    """Warn if graph.db is older than threshold.

    Threshold is configurable via .gauntlet/config.json:
    {"stale_threshold_hours": 12}
    """
    db_path = gauntlet_dir / "graph.db"
    if not db_path.exists():
        return None

    threshold = default_threshold_hours
    config_path = gauntlet_dir / "config.json"
    if config_path.exists():
        try:
            data = json.loads(config_path.read_text())
            threshold = float(data.get("stale_threshold_hours", threshold))
        except (
            json.JSONDecodeError,
            OSError,
            TypeError,
            ValueError,
            AttributeError,  # config.json holds JSON that is not an object
        ) as exc:
            print(
                f"gauntlet: ignoring stale_threshold_hours in {config_path}: {exc}; "
                f"using {default_threshold_hours:g}h",
                file=sys.stderr,
            )

    try:
        mtime = db_path.stat().st_mtime
    except OSError:
        return None
    age_hours = (time.time() - mtime) / _SECONDS_PER_HOUR

    if age_hours <= threshold:
        return None

    hours_display = int(age_hours)
    return (
        f"Graph is {hours_display}h old (threshold: {int(threshold)}h). "
        f"Run `/gauntlet-graph build` to refresh."
    )


def _analyze_into(
    db_path: Path,
    budget: float,
    outcome: list[dict[str, Any]],
    failure: list[Exception],
) -> None:
    """Run the blast radius on its own thread, which owns the connection."""
    try:
        from gauntlet.blast_radius import analyze_changes
        from gauntlet.graph import GraphStore

        graph = GraphStore(str(db_path))
        try:
            # analyze_changes runs git diff, whose default budget is 10s
            # against this hook's 2s cap in hooks.json.
            outcome.append(analyze_changes(graph, base_ref="HEAD", timeout=budget))
        finally:
            graph.close()
    except Exception as exc:  # advisory: the caller reports it and moves on
        failure.append(exc)


def _graph_risk_context(
    gauntlet_dir: Path, deadline: float | None = None
) -> str | None:
    """Run blast radius analysis and return context if high-risk changes found.

    Returns a warning string for high-risk commits, or None if the graph
    is unavailable, risk is low, or too little of the deadline is left.
    """
    if not _GRAPH_AVAILABLE:
        return None

    db_path = gauntlet_dir / "graph.db"
    if not db_path.exists():
        return None

    # The analysis is advisory, so it is the first thing to go when the
    # gate is short of time: the decision itself needs the reserve.
    left = (deadline if deadline is not None else _new_deadline()) - time.monotonic()
    budget = min(left - _DECISION_RESERVE_SECONDS, _GIT_TIMEOUT_SECONDS)
    if budget <= 0:
        print(
            "[gauntlet-precommit-gate] blast radius skipped: git is too slow "
            "for the hook's time budget",
            file=sys.stderr,
        )
        return None

    from gauntlet.build_lock import writer_busy

    if writer_busy(gauntlet_dir):
        # A build is rewriting the graph. sqlite would wait up to its 5s
        # busy timeout for it, past the hook's cap.
        return None

    # The analysis's own graph walk is unbounded, and took 2s on this
    # repository's graph. It runs on a daemon thread that the gate stops
    # waiting for at the budget; an abandoned walk ends with the process.
    outcome: list[dict[str, Any]] = []
    failure: list[Exception] = []
    worker = threading.Thread(
        target=_analyze_into,
        args=(db_path, budget, outcome, failure),
        daemon=True,
    )
    worker.start()
    worker.join(budget)
    if failure:
        # The warning is advisory: report the failure, never block the commit.
        exc = failure[0]
        print(
            f"[gauntlet-precommit-gate] blast radius skipped: "
            f"{type(exc).__name__}: {exc}",
            file=sys.stderr,
        )
        return None
    if not outcome:
        print(
            "[gauntlet-precommit-gate] blast radius skipped: the analysis did "
            "not finish within the hook's time budget",
            file=sys.stderr,
        )
        return None
    report = outcome[0]

    if "error" in report:
        print(
            f"[gauntlet-precommit-gate] blast radius skipped: {report['error']}",
            file=sys.stderr,
        )
        return None

    overall = report.get("overall_risk", "none")
    if overall in ("none", "low"):
        return None

    # Build a concise warning
    lines = [f"Graph blast radius: {overall} risk"]
    priorities = report.get("review_priorities", [])[:5]
    for node_dict in priorities:
        qn = node_dict.get("qualified_name", "?")
        short = qn.rsplit("::", 1)[-1] if "::" in qn else qn
        risk = report.get("risk_scores", {}).get(qn, 0)
        lines.append(f"  {risk:.2f} {short}")

    untested = report.get("untested_functions", [])
    if untested:
        lines.append(f"  {len(untested)} untested function(s) affected")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


def _context_only(text: str) -> dict[str, Any]:
    """Wrap *text* as PreToolUse context with no permission decision.

    ``additionalContext`` is only recognized inside ``hookSpecificOutput``.
    """
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "additionalContext": text,
        }
    }


def _unreadable_index(mode: str) -> dict[str, Any] | None:
    """Deny in gate mode when git could not list the index; pass otherwise."""
    if mode != "gate":
        return None
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "Gauntlet: unable to read staged files (git failure, "
                "or git did not answer within the hook's time budget)."
            ),
        }
    }


_SCRIPT_SHELLS = frozenset({"bash", "sh", "zsh", "dash"})
# `do` as a shell word: after a separator or at a line start, never as
# the last word of `echo things to do`.
_LOOP_BODY_RE = re.compile(r"(?:^|[;&|\n])\s*do\s*$")
# One-dash flags that take the script next: -c, -lc, -xc, -ec.
_SCRIPT_FLAG_RE = re.compile(r"-[A-Za-z]*c[A-Za-z]*")


# Commands that run the rest of the line as another command.
_WRAPPERS = frozenset(
    {"env", "sudo", "nohup", "command", "exec", "time", "timeout", "nice"}
)
# Wrappers whose first plain argument is theirs, not the command: timeout 5.
_WRAPPERS_WITH_ARGUMENT = frozenset({"timeout"})
_ASSIGNMENT_RE = re.compile(r"[A-Za-z_]\w*=")
# Wrapper flags whose value is the next word: env -u NAME, sudo -u USER.
# Flags that take the next word as their value, per wrapper: sudo -n and
# time -p take none, so a shared list would eat the command after them.
_FLAGS_WITH_VALUE = {
    "sudo": frozenset({"-u", "-g", "-p", "-C"}),
    "env": frozenset({"-u", "-C"}),
    "nice": frozenset({"-n"}),
    "timeout": frozenset({"-s", "-k"}),
    "exec": frozenset({"-a"}),
}


def _strip_wrappers(words: list[str]) -> list[str]:
    """Drop leading assignments, wrappers and their flags."""
    index, wrapper, owed = 0, "", 0
    while index < len(words):
        word = words[index]
        name = word.rsplit("/", 1)[-1]
        if name in _WRAPPERS:
            wrapper = name
            owed = name in _WRAPPERS_WITH_ARGUMENT
        elif _ASSIGNMENT_RE.match(word):
            pass
        elif wrapper and word.startswith("-"):
            index += word in _FLAGS_WITH_VALUE.get(wrapper, ())
        elif owed:
            owed = 0
        else:
            break
        index += 1
    return words[index:]


def _commit_runs(command: str) -> int:
    """Count the git commits *command* can run, at least two for a loop.

    git_commit_spans splits on the outer shell's separators, so a whole
    ``bash -c "..."`` script, or a loop body, reads as one commit.
    """
    runs = 0
    for start, end in git_commit_spans(command):
        segment = command[start:end].strip()
        if segment.startswith(("do ", "do\n")) or _LOOP_BODY_RE.search(command[:start]):
            return 2
        try:
            words = shlex.split(segment)
        except ValueError:
            words = []
        words = _strip_wrappers(words)
        flags = [
            i
            for i, word in enumerate(words[1:-1], 1)
            if _SCRIPT_FLAG_RE.fullmatch(word)
        ]
        if words and words[0] == "eval":
            runs += _commit_runs(" ".join(words[1:]))
        elif words and words[0].rsplit("/", 1)[-1] in _SCRIPT_SHELLS and flags:
            runs += _commit_runs(words[flags[0] + 1])
        else:
            runs += 1
    return runs


def _one_commit_per_command() -> dict[str, Any]:
    """Deny a command that commits twice.

    The gate reads and records one index before the command runs, and git's
    pre-commit recheck consumes that record on the first commit. A second
    commit then has no record to be checked against and would pass.
    """
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                "Gauntlet: one git commit per Bash command. The gate checks "
                "the index once, before the command runs, so run each commit "
                "as its own command."
            ),
        }
    }


def _let_through(
    gauntlet_dir: Path, staged_hash: str, mode: str, risk_context: str | None
) -> dict[str, Any] | None:
    """Step aside for the commit, recording the index when gating."""
    if mode == "gate":
        record_gated_index(gauntlet_dir, staged_hash)
    return _context_only(risk_context) if risk_context else None


def main(
    hook_input: dict[str, Any], deadline: float | None = None
) -> dict[str, Any] | None:
    """Process a PreToolUse hook event.

    Returns:
    - None to pass through (no decision).
    - hookSpecificOutput with permissionDecision "allow" to allow.
    - hookSpecificOutput with permissionDecision "deny" to block.
    - hookSpecificOutput with additionalContext only, to nudge without blocking.

    ``deadline`` is the monotonic time every git call must finish by. The
    script passes one counted from its own start; None starts one now.

    """
    tool_input = hook_input.get("tool_input", {})
    command = tool_input.get("command", "")

    if not is_git_commit(command):
        return None

    gauntlet_dir = _get_gauntlet_dir()
    if gauntlet_dir is None:
        return None

    config = _load_config(gauntlet_dir)
    mode = _precommit_mode(config)

    if mode == "off":
        return None
    if mode == "gate" and _commit_runs(command) > 1:
        return _one_commit_per_command()

    if deadline is None:
        deadline = _new_deadline()
    staged_hash = _get_staged_hash(deadline)
    if not staged_hash:
        # '' means git did not answer. Recording it would make the git
        # hook refuse the commit and blame a git add that never happened.
        return _unreadable_index(mode)
    if check_pass_token(gauntlet_dir, staged_hash):
        # A passed challenge lifts this gate; it does not approve the
        # commit, which stays subject to the user's permission settings.
        return _let_through(gauntlet_dir, staged_hash, mode, None)

    # Graph-aware checks (non-blocking, adds context)
    risk_context = _graph_risk_context(gauntlet_dir, deadline)
    stale_warning = _graph_staleness_warning(gauntlet_dir)
    if stale_warning:
        risk_context = (
            f"{risk_context}\n{stale_warning}" if risk_context else stale_warning
        )

    # No valid token: generate a challenge.
    staged_files = _get_staged_files(deadline)
    if staged_files is None:
        return _unreadable_index(mode)

    developer_id = _get_developer_id(deadline)
    challenge = generate_challenge_for_files(gauntlet_dir, staged_files, developer_id)

    if challenge is None:
        # No knowledge entries: still surface risk context if present.
        return _let_through(gauntlet_dir, staged_hash, mode, risk_context)

    # Persist pending challenge so the skill can present it.
    state_dir = gauntlet_dir / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "pending_challenge.json").write_text(
        json.dumps(challenge.to_dict(), indent=2)
    )

    risk_section = f"\n\n{risk_context}" if risk_context else ""
    prompt_text = (
        f"Gauntlet challenge required before commit.\n\n"
        f"{challenge.prompt}\n\n"
        f"Answer via: gauntlet answer <your response>\n"
        f"Challenge ID: {challenge.id}"
        f"{risk_section}"
    )

    if mode == "nudge":
        return _context_only(prompt_text)

    # Default: gate mode, deny.
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": prompt_text,
        }
    }


# ---------------------------------------------------------------------------
# Script entry point
# ---------------------------------------------------------------------------


def run_gate(
    hook_input: dict[str, Any], deadline: float | None = None
) -> dict[str, Any] | None:
    """Run the gate, denying rather than raising on an internal error.

    Every other hook in this repository wraps `main()` to exit 0, so a
    crash costs a log line. This one decides whether a `git commit`
    proceeds, and for a gate silence is permission: an unhandled
    exception here exited 1 and let the commit through ungated.

    The deny is emitted at the same place a normal denial is, so the
    caller cannot tell a refused commit from a broken gate. That is the
    intended failure direction.

    ``GAUNTLET_PRECOMMIT_MODE=off`` is checked before ``main()`` runs, so
    the bypass the deny reason names still works when ``main()`` is the
    thing that is broken.
    """
    if os.environ.get("GAUNTLET_PRECOMMIT_MODE") == "off":
        return None
    try:
        return main(hook_input, deadline)
    except Exception as exc:  # a gate must not fall open on a defect
        print(f"[gauntlet-precommit-gate] internal error: {exc}", file=sys.stderr)
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": (
                    "The gauntlet pre-commit gate failed to evaluate this "
                    f"commit ({type(exc).__name__}: {exc}). It denies rather "
                    "than opening. Set GAUNTLET_PRECOMMIT_MODE=off to bypass "
                    "deliberately, or report the error above."
                ),
            }
        }


if __name__ == "__main__":
    try:
        hook_input = json.loads(sys.stdin.read())
    except (json.JSONDecodeError, OSError):
        hook_input = {}

    output = run_gate(hook_input, _HOOK_START + _RUN_BUDGET_SECONDS)
    if output is not None:
        print(json.dumps(output))
