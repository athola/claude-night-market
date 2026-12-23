#!/usr/bin/env python3
"""Mine a Claude Code session transcript into evidence for /self-improve.

Three jobs, all stdlib so the system interpreter runs them:

``mine``
    Read one transcript (``~/.claude/projects/<slug>/<session>.jsonl``) and
    emit a digest: what was asked, what ran, what it cost, what shipped, and
    typed friction signals. Each signal carries the transcript line it came
    from, so a reviewer can check it instead of trusting it.

``aggregate`` / ``dream``
    Score signal fingerprints across many digests with the friction-detector
    graduation formula. One session is an anecdote. A fingerprint that
    recurs across sessions is what the harness should change for.

``ledger``
    Record each applied improvement with the fingerprint it targets and the
    effect it predicts, then judge it against sessions that came after it.
    That judgment is what makes the loop recursive: every run grades the
    runs before it, and a change whose signal recurred is a revert
    candidate rather than a success.

The transcript format is the harness's own and is not a published schema,
so the reader takes only the fields it needs and counts what it cannot
parse instead of failing on it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterable

DIGEST_SCHEMA = "self-improve-digest/1"

#: friction-detector weights: high 3, medium 2, low 1.
WEIGHTS = {
    "hook_block": 3,
    "denial": 3,
    "interrupted": 3,
    "retry_loop": 3,
    "stop_hook_error": 2,
    "tool_error": 2,
    "edit_miss": 2,
    "bash_failure": 2,
    "compaction": 2,
    "reread": 1,
    "large_output": 1,
}

#: friction-detector tiers.
TIER_TWO = 6.0
TIER_THREE = 12.0
#: friction-detector Tier 2 recurrence rule: 3+ occurrences, 2+ sessions.
RECUR_MIN_OCCURRENCES = 3
RECUR_MIN_SESSIONS = 2

#: friction-detector recency_factor: (max age in days, factor).
_RECENCY = ((7, 1.0), (14, 0.7), (30, 0.4))
_RECENCY_FLOOR = 0.1

RETRY_THRESHOLD = 3
REREAD_THRESHOLD = 3
LARGE_OUTPUT_CHARS = 20_000
PROMPT_CHARS = 500
#: A later session must exist this many times without the signal before a
#: change counts as effective. One quiet session is luck.
EFFECTIVE_AFTER = 2

#: Exit code 1 from these means "no match" or "differs", not failure.
_QUIET_ONE = frozenset({"rg", "grep", "diff", "cmp", "test", "["})
#: Runners whose subcommand is the meaningful part of the command.
_RUNNERS = frozenset(
    {
        "uv",
        "python",
        "python3",
        "npx",
        "npm",
        "pnpm",
        "yarn",
        "poetry",
        "cargo",
        "go",
        "bun",
    }
)

_EXIT_CODE = re.compile(r"^Exit code (\d+)")
_HOOK_ERROR = re.compile(r"^\w+(?::\w+)? hook error:\s*(.*)", re.IGNORECASE)
_QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"", re.DOTALL)
# git in command position, its global options, then a verb that commits. The
# last line reads the rest of that one command for a flag that commits nothing.
_COMMITTING = re.compile(
    r"""(?:^|[;&|({\n])\s*
    (?:(?:if|then|else|do|!)\s+)*(?:\w+=\S*\s+)*
    git\s+(?:-[cC]\s+\S+\s+|--[\w-]+(?:=\S*)?\s+)*
    (?:commit|cherry-pick\s+--continue|merge|revert)(?![\w-])
    (?!(?:\\\n|[^;&|\n])*\s--(?:abort|quit|dry-run)\b)""",
    re.VERBOSE,
)
_COMMAND_NAME = re.compile(r"<command-name>\s*([^<]+?)\s*</command-name>")
_COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
_PASSED = re.compile(r"(\d+) passed")
_FAILED = re.compile(r"(\d+) failed")
_ENV_ASSIGN = re.compile(r"^(?:\w+=\S*\s+)+")
# A heredoc's body is input to its command, not further statements.
_HEREDOC_BODY = re.compile(
    r"<<-?\s*['\"]?(\w+)['\"]?.*?\n.*?^\s*\1\s*$", re.DOTALL | re.MULTILINE
)


def _store_root() -> Path:
    override = os.environ.get("SELF_IMPROVE_HOME")
    return Path(override) if override else Path.home() / ".claude" / "self-improve"


def fingerprint(kind: str, text: str) -> str:
    """Return a print that matches the same friction in another session.

    Paths, hex and numbers vary between occurrences of one problem, so they
    are replaced with placeholders before comparison.
    """
    norm = text.lower()
    norm = re.sub(r"(?:[a-z]:)?(?:/[\w.\-@+]+)+/?", "<path>", norm)
    norm = re.sub(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{7,40}\b", "<hex>", norm)
    norm = re.sub(r"\d+", "<n>", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return f"{kind}:{norm[:80].rstrip()}"


def _matchable(printed: str) -> str:
    """Normalize a print that may have been typed by hand.

    A kind the miner never emits is free text and is returned as it is.
    """
    kind, _, text = printed.partition(":")
    return fingerprint(kind, text) if kind in WEIGHTS else printed


def _targets_hit(printed: str) -> set[str]:
    """Return every print a later signal counts as a recurrence of.

    ``_Miner.finish`` reports a head that failed RETRY_THRESHOLD times as one
    retry_loop and drops its bash_failure prints, so the loop stands for both.
    """
    hit = {_matchable(printed)}
    kind, _, head = printed.partition(":")
    if kind == "retry_loop":
        hit.add(fingerprint("bash_failure", f"{head} exit <n>"))
    return hit


def _made_commit(command: str) -> bool:
    """Tell whether a shell command that succeeded made a commit."""
    code = _QUOTED.sub("Q", _HEREDOC_BODY.sub("", command))
    return bool(_COMMITTING.search(code))


def _simple_head(segment: str) -> str:
    """Name one simple command by its first words, without flags or redirects."""
    producer = segment.split("|", maxsplit=1)[0]
    words = [
        w
        for w in _ENV_ASSIGN.sub("", producer.strip()).split()
        if not w.startswith("-") and "<" not in w and ">" not in w
    ]
    if not words:
        return ""
    keep = 3 if words[0] in _RUNNERS else 2
    return " ".join(words[:keep])


def command_head(command: str) -> str:
    """Name the part of a shell command that set its exit status.

    A sequence exits with its last statement's status, so earlier
    statements are dropped. Any link of an ``&&``/``||`` chain can be the
    one that stopped it, so a chain is named by all of its links. A
    pipeline exits with its last command's status, but that is usually a
    filter such as ``tail``, so it is named by its producer.
    """
    body = _HEREDOC_BODY.sub("", command)
    statements = [s.strip() for s in re.split(r"[;\n]", body) if s.strip()]
    links: list[str] = []
    for statement in reversed(statements):
        parts = [p.strip() for p in re.split(r"&&|\|\|", statement) if p.strip()]
        links = [p for p in parts if not p.startswith("cd ")]
        if links:
            break
    heads = [h for h in (_simple_head(link) for link in links) if h]
    return " && ".join(heads)


def project_dir_for(cwd: Path, home: Path | None = None) -> Path:
    """Return the directory the harness keeps this project's transcripts in."""
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
    return (home or Path.home()) / ".claude" / "projects" / slug


def earlier_sessions(project_dir: Path, exclude: str | None = None) -> list[Path]:
    """Return project_dir's transcripts newest first, without ``exclude``.

    Without ``exclude`` the newest file is taken to be the running session,
    which is still being written, and is left out.
    """
    candidates = sorted(
        project_dir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    if exclude is None and candidates:
        exclude = candidates[0].stem
    return [p for p in candidates if p.stem != exclude]


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    return ""


def _signal(kind: str, text: str, line: int, uuid: str | None, **detail: Any) -> dict:
    return {
        "kind": kind,
        "fingerprint": fingerprint(kind, text),
        "weight": WEIGHTS[kind],
        "detail": {"text": text[:300], **detail},
        "evidence": {"line": line, "uuid": uuid},
    }


class _Miner:
    """One pass over a transcript, accumulating the digest's parts."""

    def __init__(self) -> None:
        self.meta: dict[str, Any] = {}
        self.timestamps: list[str] = []
        self.counts: Counter[str] = Counter()
        self.tools: dict[str, dict[str, int]] = defaultdict(
            lambda: {"calls": 0, "errors": 0, "output_chars": 0}
        )
        self.tokens: Counter[str] = Counter()
        self.seen_messages: set[str] = set()
        self.uses: dict[str, tuple[str, dict, int]] = {}
        self.prompts: list[str] = []
        self.skills: list[str] = []
        self.subagents: list[str] = []
        self.reads: dict[str, list[int]] = defaultdict(list)
        self.edited: list[str] = []
        self.signals: list[dict] = []
        self.bash_failures: dict[str, list[dict]] = defaultdict(list)
        self.outcomes: Counter[str] = Counter()

    def feed(self, record: dict, line: int) -> None:
        for key in ("sessionId", "gitBranch", "cwd"):
            if record.get(key) and key not in self.meta:
                self.meta[key] = record[key]
        if isinstance(record.get("timestamp"), str):
            self.timestamps.append(record["timestamp"])

        kind = record.get("type")
        if kind == "assistant":
            self._assistant(record, line)
        elif kind == "user":
            self._user(record, line)
        elif kind == "system":
            self._system(record, line)

    def _assistant(self, record: dict, line: int) -> None:
        message = record.get("message") or {}
        self.counts["assistant_records"] += 1
        usage = message.get("usage")
        # One response can be split across several records that repeat
        # the same usage block, so count each message id once.
        key = message.get("id") or f"line:{line}"
        if isinstance(usage, dict) and key not in self.seen_messages:
            self.seen_messages.add(key)
            self.tokens["input"] += usage.get("input_tokens", 0) or 0
            self.tokens["output"] += usage.get("output_tokens", 0) or 0
            self.tokens["cache_read"] += usage.get("cache_read_input_tokens", 0) or 0
            self.tokens["cache_write"] += (
                usage.get("cache_creation_input_tokens", 0) or 0
            )
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = block.get("name", "?")
            raw_input = block.get("input")
            tool_input: dict[str, Any] = (
                raw_input if isinstance(raw_input, dict) else {}
            )
            self.uses[block.get("id", "")] = (name, tool_input, line)
            self.tools[name]["calls"] += 1
            self.counts["tool_calls"] += 1
            if name == "Skill" and tool_input.get("skill"):
                if tool_input["skill"] not in self.skills:
                    self.skills.append(tool_input["skill"])
            elif name in ("Agent", "Task", "Workflow"):
                label = tool_input.get("description") or tool_input.get("name") or ""
                self.subagents.append(f"{name}: {label}")
            elif name == "Read" and tool_input.get("file_path"):
                self.reads[tool_input["file_path"]].append(line)
            elif name in ("Edit", "Write", "NotebookEdit") and tool_input.get(
                "file_path"
            ):
                if tool_input["file_path"] not in self.edited:
                    self.edited.append(tool_input["file_path"])

    def _user(self, record: dict, line: int) -> None:
        message = record.get("message") or {}
        content = message.get("content")
        blocks = content if isinstance(content, list) else []
        results = [
            b for b in blocks if isinstance(b, dict) and b.get("type") == "tool_result"
        ]
        if not results:
            self._prompt(record, _text_of(content), line)
            return
        decision = record.get("permissionDecision")
        decision = decision if isinstance(decision, dict) else {}
        tool_use_result = record.get("toolUseResult")
        for block in results:
            self._tool_result(block, record, line, decision, tool_use_result)

    def _prompt(self, record: dict, text: str, line: int) -> None:
        text = text.strip()
        if record.get("isMeta") or record.get("isCompactSummary") or not text:
            return
        # A slash command arrives wrapped in tags and is still what the
        # person asked for. Reminders and local command output are harness
        # traffic.
        if text.startswith("<"):
            name = _COMMAND_NAME.search(text)
            if not name:
                return
            args = _COMMAND_ARGS.search(text)
            text = f"{name.group(1)} {args.group(1).strip() if args else ''}".strip()
        if text.startswith("[Request interrupted by user"):
            self.signals.append(
                _signal(
                    "interrupted", "user interrupted the turn", line, record.get("uuid")
                )
            )
            return
        self.prompts.append(text[:PROMPT_CHARS])
        self.counts["user_prompts"] += 1

    def _tool_result(
        self,
        block: dict,
        record: dict,
        line: int,
        decision: dict,
        tool_use_result: Any,
    ) -> None:
        name, tool_input, _ = self.uses.get(block.get("tool_use_id", ""), ("?", {}, 0))
        text = _text_of(block.get("content"))
        uuid = record.get("uuid")
        is_error = bool(block.get("is_error"))
        self.tools[name]["output_chars"] += len(text)
        if is_error:
            self.tools[name]["errors"] += 1
            self.counts["tool_errors"] += 1

        if len(text) > LARGE_OUTPUT_CHARS:
            self.signals.append(
                _signal("large_output", f"{name} output", line, uuid, chars=len(text))
            )
        if isinstance(tool_use_result, dict) and tool_use_result.get("interrupted"):
            self.signals.append(
                _signal("interrupted", f"{name} interrupted", line, uuid)
            )

        if name == "Bash":
            self._bash(tool_input.get("command", ""), text, is_error, line, uuid)

        rejected = decision.get("decision") == "reject"
        hook_match = _HOOK_ERROR.match(text)
        if rejected and decision.get("source") == "hook" or (is_error and hook_match):
            reason = hook_match.group(1) if hook_match else text
            self.signals.append(
                _signal(
                    "hook_block",
                    f"{name}: {reason.splitlines()[0] if reason else ''}",
                    line,
                    uuid,
                    tool=name,
                )
            )
            return
        if rejected:
            self.signals.append(
                _signal(
                    "denial",
                    f"{name}: {decision.get('source', '?')}",
                    line,
                    uuid,
                    tool=name,
                )
            )
            return
        if not is_error or name == "Bash":
            return
        first = text.strip().splitlines()[0] if text.strip() else "error"
        missed = name in ("Edit", "MultiEdit") and (
            "not found" in text.lower() or "string to replace" in text.lower()
        )
        kind = "edit_miss" if missed else "tool_error"
        self.signals.append(_signal(kind, f"{name}: {first}", line, uuid, tool=name))

    def _bash(
        self, command: str, text: str, is_error: bool, line: int, uuid: Any
    ) -> None:
        passed = _PASSED.findall(text)
        failed = _FAILED.findall(text)
        self.outcomes["test_runs"] += max(len(passed), len(failed))
        self.outcomes["tests_passed"] += sum(int(n) for n in passed)
        self.outcomes["tests_failed"] += sum(int(n) for n in failed)
        if not is_error and _made_commit(command):
            self.outcomes["commits"] += 1
        code_match = _EXIT_CODE.match(text)
        if not is_error or not code_match:
            return
        head = command_head(command)
        code = int(code_match.group(1))
        if code == 1 and " && " not in head and head.split(" ")[0] in _QUIET_ONE:
            return
        lines = text.strip().splitlines()
        tail = lines[-1] if len(lines) > 1 else ""
        self.bash_failures[head].append(
            _signal(
                "bash_failure",
                f"{head} exit {code}",
                line,
                uuid,
                command=command[:300],
                exit_code=code,
                last_line=tail[:200],
            )
        )

    def _system(self, record: dict, line: int) -> None:
        subtype = record.get("subtype")
        if subtype == "compact_boundary":
            self.counts["compactions"] += 1
            self.signals.append(
                _signal("compaction", "context compacted", line, record.get("uuid"))
            )
        elif subtype == "stop_hook_summary" and record.get("hookErrors"):
            errors = record["hookErrors"]
            first = (
                str(errors[0]) if isinstance(errors, list) and errors else str(errors)
            )
            self.signals.append(
                _signal("stop_hook_error", first[:200], line, record.get("uuid"))
            )

    def finish(self, transcript: Path) -> dict:
        signals = list(self.signals)
        for head, failures in self.bash_failures.items():
            if len(failures) >= RETRY_THRESHOLD:
                loop = _signal(
                    "retry_loop",
                    head,
                    failures[0]["evidence"]["line"],
                    failures[0]["evidence"]["uuid"],
                    count=len(failures),
                    lines=[f["evidence"]["line"] for f in failures],
                )
                signals.append(loop)
            else:
                signals.extend(failures)
        for path, lines in self.reads.items():
            if len(lines) >= REREAD_THRESHOLD:
                signals.append(
                    _signal(
                        "reread",
                        "file read repeatedly",
                        lines[0],
                        None,
                        path=path,
                        count=len(lines),
                        lines=lines,
                    )
                )
        signals.sort(key=lambda s: s["evidence"]["line"])

        stamps = sorted(self.timestamps)
        return {
            "schema": DIGEST_SCHEMA,
            "session_id": self.meta.get("sessionId", transcript.stem),
            "transcript": str(transcript),
            "branch": self.meta.get("gitBranch"),
            "cwd": self.meta.get("cwd"),
            "started": stamps[0] if stamps else None,
            "ended": stamps[-1] if stamps else None,
            "counts": {
                "user_prompts": self.counts["user_prompts"],
                "assistant_records": self.counts["assistant_records"],
                "tool_calls": self.counts["tool_calls"],
                "tool_errors": self.counts["tool_errors"],
                "compactions": self.counts["compactions"],
                "malformed_lines": self.counts["malformed_lines"],
            },
            "tools": dict(sorted(self.tools.items())),
            "tokens": dict(self.tokens),
            "outcomes": {
                "commits": self.outcomes["commits"],
                "test_runs": self.outcomes["test_runs"],
                "tests_passed": self.outcomes["tests_passed"],
                "tests_failed": self.outcomes["tests_failed"],
            },
            "prompts": self.prompts,
            "skills": self.skills,
            "subagents": self.subagents,
            "files": {
                "edited": self.edited,
                "most_read": dict(
                    sorted(
                        ((p, len(v)) for p, v in self.reads.items()),
                        key=lambda kv: -kv[1],
                    )[:15]
                ),
            },
            "signals": signals,
        }


def mine(transcript: Path) -> dict:
    """Return the digest of one transcript."""
    miner = _Miner()
    with transcript.open(encoding="utf-8", errors="replace") as handle:
        for number, raw in enumerate(handle, start=1):
            if not raw.strip():
                continue
            try:
                record = json.loads(raw)
            except json.JSONDecodeError:
                miner.counts["malformed_lines"] += 1
                continue
            if isinstance(record, dict):
                miner.feed(record, number)
    return miner.finish(transcript)


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _recency(age_days: float) -> float:
    for max_age, factor in _RECENCY:
        if age_days <= max_age:
            return factor
    return _RECENCY_FLOOR


def aggregate(digests: Iterable[dict], now: datetime | None = None) -> list[dict]:
    """Score each fingerprint across digests, highest first.

    ``score = sum(weight * recency)``, with recency taken from each session's
    start. Tier 2 and above also need the friction-detector recurrence rule,
    3+ occurrences across 2+ sessions. A per-session average was used before
    and fell when a pattern showed up in one more session.
    """
    now = now or datetime.now(timezone.utc)
    weighted: dict[str, float] = defaultdict(float)
    occurrences: Counter[str] = Counter()
    sessions: dict[str, set[str]] = defaultdict(set)
    example: dict[str, dict] = {}
    for digest in digests:
        started = _parse_time(digest.get("started")) or now
        factor = _recency((now - started).total_seconds() / 86400)
        for signal in digest.get("signals", []):
            fp = signal["fingerprint"]
            weighted[fp] += signal.get("weight", 1) * factor
            occurrences[fp] += 1
            sessions[fp].add(digest.get("session_id", ""))
            example.setdefault(fp, {**signal, "session_id": digest.get("session_id")})
    rows = []
    for fp, total in weighted.items():
        score = total
        recurs = (
            occurrences[fp] >= RECUR_MIN_OCCURRENCES
            and len(sessions[fp]) >= RECUR_MIN_SESSIONS
        )
        if not recurs:
            tier = 1
        else:
            tier = 3 if score >= TIER_THREE else 2 if score >= TIER_TWO else 1
        rows.append(
            {
                "fingerprint": fp,
                "score": round(score, 3),
                "tier": tier,
                "occurrences": occurrences[fp],
                "sessions": len(sessions[fp]),
                "example": example[fp],
            }
        )
    return sorted(rows, key=lambda r: (-r["score"], r["fingerprint"]))


def _load_ledger(path: Path) -> list[dict]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} is not a ledger: expected a JSON list")
    return data


@dataclass(frozen=True)
class Improvement:
    """An applied change and the falsifiable claim it makes.

    ``fingerprint`` names the signal the change targets, ``prediction`` says
    what should happen to it, and ``ref`` is where the change lives (commit,
    PR or file), so a recurred verdict leads straight to what to revert.
    """

    fingerprint: str
    change: str
    prediction: str
    ref: str

    def __post_init__(self) -> None:
        """Refuse an improvement that makes no checkable claim."""
        empty = [k for k, v in asdict(self).items() if not v.strip()]
        if empty:
            raise ValueError(f"improvement fields may not be empty: {', '.join(empty)}")


def record_ledger(
    path: Path, improvement: Improvement, when: str | None = None
) -> dict:
    """Append an applied improvement to the ledger and return the entry."""
    entries = _load_ledger(path)
    entry = {
        "id": f"SI-{len(entries) + 1:03d}",
        **asdict(improvement),
        "when": when or datetime.now(timezone.utc).isoformat(),
    }
    entries.append(entry)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")
    return entry


def assess_ledger(path: Path, digests: Iterable[dict]) -> list[dict]:
    """Judge each ledger entry against sessions that started after it.

    ``recurred``: the targeted fingerprint appeared again, or its Bash failure
    grew into a retry loop, so the change did not do what it predicted.
    ``effective``: it stayed absent across ``EFFECTIVE_AFTER`` later sessions.
    ``pending``: too few later sessions. ``manual``: the fingerprint is of a
    kind the miner never emits, so its absence proves nothing and a person
    checks the prediction.
    """
    digests = list(digests)
    verdicts = []
    for entry in _load_ledger(path):
        since = _parse_time(entry.get("when"))
        target = _matchable(entry["fingerprint"])
        later = [
            d
            for d in digests
            if since is None or ((_parse_time(d.get("started")) or since) > since)
        ]
        hits = [
            d.get("session_id")
            for d in later
            if any(target in _targets_hit(s["fingerprint"]) for s in d["signals"])
        ]
        if entry["fingerprint"].split(":", 1)[0] not in WEIGHTS:
            verdict = "manual"
        elif hits:
            verdict = "recurred"
        elif len(later) >= EFFECTIVE_AFTER:
            verdict = "effective"
        else:
            verdict = "pending"
        verdicts.append(
            {
                **entry,
                "verdict": verdict,
                "later_sessions": len(later),
                "recurred_in": hits,
            }
        )
    return verdicts


def _load_digests(directory: Path) -> list[dict]:
    digests = []
    for path in sorted(directory.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            print(f"skipping unreadable digest {path}", file=sys.stderr)
            continue
        if isinstance(data, dict) and data.get("schema") == DIGEST_SCHEMA:
            digests.append(data)
    return digests


def _emit(payload: Any, out: str | None) -> None:
    text = json.dumps(payload, indent=2) + "\n"
    if out:
        Path(out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def _store(digest: dict) -> Path:
    directory = _store_root() / "digests"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{digest['session_id']}.json"
    path.write_text(json.dumps(digest, indent=2) + "\n", encoding="utf-8")
    return path


def _transcripts(args: argparse.Namespace, count: int) -> list[Path]:
    if getattr(args, "transcript", None):
        return [Path(args.transcript)]
    project = (
        Path(args.project_dir) if args.project_dir else project_dir_for(Path(args.cwd))
    )
    if getattr(args, "current", False):
        newest = earlier_sessions(project, exclude="")[:1]
        if not newest:
            raise FileNotFoundError(f"no transcript in {project}")
        return newest
    chosen = earlier_sessions(project, args.exclude_session)[:count]
    if not chosen:
        raise FileNotFoundError(f"no earlier transcript in {project}")
    return chosen


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def where(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--cwd", default=os.getcwd(), help="project whose sessions to read"
        )
        p.add_argument("--project-dir", help="transcript directory, overriding --cwd")
        p.add_argument(
            "--exclude-session",
            help="session id to skip; default skips the newest, the running session",
        )

    mine_p = sub.add_parser("mine", help="digest one transcript")
    mine_p.add_argument(
        "--transcript", help="transcript path; default the previous session"
    )
    where(mine_p)
    mine_p.add_argument(
        "--current",
        action="store_true",
        help="mine the running session, for a session resumed after compaction",
    )
    mine_p.add_argument(
        "--store", action="store_true", help="also save under the digest store"
    )
    mine_p.add_argument("--out", help="write JSON here instead of stdout")

    dream_p = sub.add_parser(
        "dream", help="digest the last N sessions and aggregate them"
    )
    dream_p.add_argument("--sessions", type=int, default=10)
    where(dream_p)
    dream_p.add_argument("--min-tier", type=int, default=2)
    dream_p.add_argument("--out")

    agg_p = sub.add_parser("aggregate", help="score fingerprints across stored digests")
    agg_p.add_argument("--digests", help="digest directory; default the store")
    agg_p.add_argument("--out")

    ledger_p = sub.add_parser("ledger", help="record or assess applied improvements")
    ledger_sub = ledger_p.add_subparsers(dest="action", required=True)
    rec = ledger_sub.add_parser("record")
    rec.add_argument("--fingerprint", required=True)
    rec.add_argument("--change", required=True)
    rec.add_argument("--prediction", required=True)
    rec.add_argument(
        "--ref", required=True, help="commit, PR or file the change lives in"
    )
    rec.add_argument("--ledger")
    ass = ledger_sub.add_parser("assess")
    ass.add_argument("--digests")
    ass.add_argument("--ledger")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command line and return its exit status."""
    args = _parser().parse_args(argv)
    store = _store_root()
    try:
        if args.command == "mine":
            digest = mine(_transcripts(args, 1)[0])
            if args.store:
                _store(digest)
            _emit(digest, args.out)
        elif args.command == "dream":
            digests = []
            for path in _transcripts(args, args.sessions):
                digest = mine(path)
                _store(digest)
                digests.append(digest)
            rows = [r for r in aggregate(digests) if r["tier"] >= args.min_tier]
            _emit({"sessions": len(digests), "graduating": rows}, args.out)
        elif args.command == "aggregate":
            directory = Path(args.digests) if args.digests else store / "digests"
            _emit(aggregate(_load_digests(directory)), args.out)
        else:
            ledger = Path(args.ledger) if args.ledger else store / "ledger.json"
            if args.action == "record":
                entry = record_ledger(
                    ledger,
                    Improvement(
                        args.fingerprint, args.change, args.prediction, args.ref
                    ),
                )
                _emit(entry, None)
            else:
                directory = Path(args.digests) if args.digests else store / "digests"
                _emit(assess_ledger(ledger, _load_digests(directory)), None)
    except (FileNotFoundError, ValueError) as exc:
        print(f"self_improve: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
