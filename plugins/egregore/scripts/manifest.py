"""Manifest state management for egregore work items and pipeline progress.

The orchestrator drives ``.egregore/manifest.json`` through this file's
command line rather than by editing JSON by hand::

    python3 scripts/manifest.py init --prompt "Refactor auth" [--bounded]
    python3 scripts/manifest.py start-session
    python3 scripts/manifest.py next
    python3 scripts/manifest.py advance wrk_001
    python3 scripts/manifest.py fail wrk_001 --reason "tests red"
    python3 scripts/manifest.py decide wrk_001 --step code-review --chose pass --why ok

Every command prints JSON. Keys this module does not model, such as the
run mode (``indefinite``, ``mode``, ``time_window``, ``started_at``),
survive a load and save unchanged.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _vendored_leyline_atomic_file import file_lock, write_atomic

#: Entries kept in the history log. The manifest is rewritten on every save
#: and an indefinite run appends forever, so the oldest entries are dropped.
HISTORY_LIMIT = 1000

PIPELINE: dict[str, list[str]] = {
    "intake": ["parse", "validate", "prioritize"],
    "build": ["brainstorm", "specify", "blueprint", "execute"],
    "quality": [
        "code-review",
        "unbloat",
        "code-refinement",
        "update-tests",
        "update-docs",
    ],
    "ship": ["prepare-pr", "pr-review", "fix-pr", "merge"],
}

STAGE_ORDER: list[str] = ["intake", "build", "quality", "ship"]


def _make_slug(text: str, max_len: int = 30) -> str:
    """Create a branch-safe slug from arbitrary text."""
    slug = text.lower().strip()
    # Strip leading # (issue refs)
    slug = slug.lstrip("#")
    # Replace non-alphanum with hyphens
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    # Collapse multiple hyphens
    slug = re.sub(r"-+", "-", slug)
    slug = slug.strip("-")
    return slug[:max_len].rstrip("-")


def _unmodeled(cls: type, data: dict[str, Any]) -> dict[str, Any]:
    """Return the entries of *data* that are not fields of *cls*."""
    known = {f.name for f in fields(cls)} - {"extra"}
    return {k: v for k, v in data.items() if k not in known}


def _now_iso() -> str:
    """Return current UTC time as ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


@dataclass
class WorkItem:
    """A single work item tracked by the egregore manifest."""

    id: str
    source: str
    source_ref: str
    branch: str = ""
    pipeline_stage: str = "intake"
    pipeline_step: str = "parse"
    started_at: str = field(default_factory=_now_iso)
    decisions: list[dict[str, Any]] = field(default_factory=list)
    attempts: int = 0
    max_attempts: int = 3
    status: str = "active"
    failure_reason: str | None = None
    quality_config: dict[str, Any] = field(default_factory=dict)
    worktree_path: str = ""
    # Keys this class does not model, written back as they were read.
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dictionary."""
        return {
            **self.extra,
            "id": self.id,
            "source": self.source,
            "source_ref": self.source_ref,
            "branch": self.branch,
            "pipeline_stage": self.pipeline_stage,
            "pipeline_step": self.pipeline_step,
            "started_at": self.started_at,
            "decisions": list(self.decisions),
            "attempts": self.attempts,
            "max_attempts": self.max_attempts,
            "status": self.status,
            "failure_reason": self.failure_reason,
            "quality_config": dict(self.quality_config),
            "worktree_path": self.worktree_path,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkItem:
        """Deserialize from a plain dictionary."""
        return cls(
            id=data["id"],
            source=data["source"],
            source_ref=data["source_ref"],
            branch=data.get("branch", ""),
            pipeline_stage=data.get("pipeline_stage", "intake"),
            pipeline_step=data.get("pipeline_step", "parse"),
            started_at=data.get("started_at", _now_iso()),
            decisions=data.get("decisions", []),
            attempts=data.get("attempts", 0),
            max_attempts=data.get("max_attempts", 3),
            status=data.get("status", "active"),
            failure_reason=data.get("failure_reason"),
            quality_config=data.get("quality_config", {}),
            worktree_path=data.get("worktree_path", ""),
            extra=_unmodeled(cls, data),
        )


@dataclass
class Manifest:
    """Persistent state for egregore work items and pipeline progress."""

    project_dir: str
    work_items: list[WorkItem] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(default_factory=_now_iso)
    session_count: int = 0
    continuation_count: int = 0
    max_concurrent_worktrees: int = 3
    # Keys this class does not model (run mode, pidfile metadata),
    # written back as they were read.
    extra: dict[str, Any] = field(default_factory=dict)

    def _next_id(self) -> str:
        """Generate the next sequential work item ID."""
        if not self.work_items:
            return "wrk_001"
        nums = []
        for item in self.work_items:
            parts = item.id.split("_")
            if len(parts) == 2 and parts[1].isdigit():
                nums.append(int(parts[1]))
        max_num = max(nums) if nums else 0
        return f"wrk_{max_num + 1:03d}"

    def _find_item(self, item_id: str) -> WorkItem:
        """Look up a work item by ID."""
        for item in self.work_items:
            if item.id == item_id:
                return item
        raise KeyError(f"No work item with id: {item_id}")

    def add_work_item(
        self,
        source: str,
        source_ref: str,
    ) -> WorkItem:
        """Add a new work item to the manifest.

        Generates a sequential ID like "wrk_001" and a branch name
        like "egregore/wrk-001-slug".
        """
        item_id = self._next_id()
        slug = _make_slug(source_ref)
        branch_id = item_id.replace("_", "-")
        if slug:
            branch = f"egregore/{branch_id}-{slug}"
        else:
            branch = f"egregore/{branch_id}"

        item = WorkItem(
            id=item_id,
            source=source,
            source_ref=source_ref,
            branch=branch,
            pipeline_stage=STAGE_ORDER[0],
            pipeline_step=PIPELINE[STAGE_ORDER[0]][0],
        )
        self.work_items.append(item)
        return item

    def advance(self, item_id: str) -> None:
        """Advance a work item to the next pipeline step.

        Moves to the next step within the current stage, or to the
        first step of the next stage, or marks the item completed if
        it has finished the last step of the last stage.
        """
        item = self._find_item(item_id)

        if item.status != "active":
            return

        stage = item.pipeline_stage
        step = item.pipeline_step
        if stage not in PIPELINE:
            item.status = "failed"
            item.failure_reason = f"Corrupt pipeline stage: {stage!r}"
            return
        steps = PIPELINE[stage]
        try:
            step_idx = steps.index(step)
        except ValueError:
            item.status = "failed"
            item.failure_reason = f"Corrupt pipeline step: {step!r} not in {stage}"
            return

        if step_idx + 1 < len(steps):
            # More steps in this stage
            item.pipeline_step = steps[step_idx + 1]
            item.attempts = 0
        else:
            # Move to the next stage
            stage_idx = STAGE_ORDER.index(stage)
            if stage_idx + 1 < len(STAGE_ORDER):
                next_stage = STAGE_ORDER[stage_idx + 1]
                item.pipeline_stage = next_stage
                item.pipeline_step = PIPELINE[next_stage][0]
                item.attempts = 0
            else:
                # Pipeline complete
                item.status = "completed"

    def fail_current_step(self, item_id: str, reason: str) -> None:
        """Record a failure on the current step.

        Increments attempts. If attempts >= max_attempts, marks the
        item as failed.
        """
        item = self._find_item(item_id)
        item.attempts += 1
        if item.attempts >= item.max_attempts:
            item.status = "failed"
            item.failure_reason = reason

    def next_active_item(self) -> WorkItem | None:
        """Return the first work item with status 'active', or None."""
        for item in self.work_items:
            if item.status == "active":
                return item
        return None

    def record_decision(
        self,
        item_id: str,
        step: str,
        chose: str,
        why: str,
    ) -> None:
        """Record a decision made during a pipeline step."""
        item = self._find_item(item_id)
        item.decisions.append(
            {
                "step": step,
                "chose": chose,
                "why": why,
            }
        )

    def record_history(self, event: str, detail: str) -> None:
        """Append an entry to the manifest's history log.

        Args:
            event: Short label for the event (e.g. "advance", "fail").
            detail: Human-readable description of what happened.

        """
        self.history.append(
            {
                "timestamp": _now_iso(),
                "event": event,
                "detail": detail,
            }
        )
        del self.history[:-HISTORY_LIMIT]

    def to_dict(self) -> dict[str, Any]:
        """Serialize the entire manifest to a plain dictionary."""
        return {
            **self.extra,
            "project_dir": self.project_dir,
            "work_items": [wi.to_dict() for wi in self.work_items],
            "history": list(self.history),
            "created_at": self.created_at,
            "session_count": self.session_count,
            "continuation_count": self.continuation_count,
            "max_concurrent_worktrees": self.max_concurrent_worktrees,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Manifest:
        """Deserialize from a plain dictionary."""
        m = cls(
            project_dir=data["project_dir"],
            created_at=data.get("created_at", _now_iso()),
            session_count=data.get("session_count", 0),
            continuation_count=data.get("continuation_count", 0),
            max_concurrent_worktrees=data.get("max_concurrent_worktrees", 3),
            extra=_unmodeled(cls, data),
        )
        # The hooks and the watchdog accept "items" as well, so a
        # manifest written with that key must not load as empty.
        raw_items = data.get("work_items")
        if raw_items is None:
            raw_items = m.extra.pop("items", [])
        m.work_items = [WorkItem.from_dict(wi) for wi in raw_items]
        m.history = list(data.get("history", []))
        return m


def save_manifest(manifest: Manifest, path: Path) -> None:
    """Save a manifest to JSON, creating parent directories as needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(path, json.dumps(manifest.to_dict(), indent=2), mode=None)


def load_manifest(path: Path) -> Manifest:
    """Load a manifest from a JSON file."""
    path = Path(path)
    with open(path) as f:
        data = json.load(f)
    return Manifest.from_dict(data)


DEFAULT_MANIFEST = Path(".egregore") / "manifest.json"

#: Statuses ``next`` moves back to active. With active, which ``next``
#: looks for first, these are the ``ACTIVE_STATUSES`` of
#: ``hooks/_manifest_utils.py`` and the watchdog's jq filter, so ``next``
#: never reports "done" while the Stop hook still sees work.
RESUMABLE_STATUSES = ("pending", "paused")


def _cmd_next(args: argparse.Namespace) -> dict[str, Any] | None:
    """Return the next item to work on, resuming a paused or pending one."""
    manifest = load_manifest(args.manifest)
    item = manifest.next_active_item()
    if item is None:
        item = next(
            (i for i in manifest.work_items if i.status in RESUMABLE_STATUSES),
            None,
        )
        if item is None:
            return None
        manifest.record_history("resume", f"{item.id} was {item.status}")
        item.status = "active"
        save_manifest(manifest, args.manifest)
    return item.to_dict()


def _require_active(manifest: Manifest, item_id: str) -> None:
    status = manifest._find_item(item_id).status
    if status != "active":
        raise ValueError(f"{item_id} is {status}, not active; run next first")


def _cmd_init(args: argparse.Namespace) -> dict[str, Any]:
    if args.manifest.exists():
        raise FileExistsError(
            f"{args.manifest} already exists; use the add command instead"
        )
    manifest = Manifest(project_dir=str(Path(args.project_dir).resolve()))
    for prompt in args.prompt:
        manifest.add_work_item(source="prompt", source_ref=prompt[:200])
    for issue in args.issue:
        manifest.add_work_item(source="github-issue", source_ref=f"#{issue}")
    if args.bounded:
        manifest.extra["mode"] = "bounded"
        manifest.extra["indefinite"] = False
    else:
        manifest.extra["indefinite"] = True
    manifest.extra["time_window"] = args.window
    manifest.extra["started_at"] = _now_iso()
    manifest.record_history("init", f"{len(manifest.work_items)} work items")
    save_manifest(manifest, args.manifest)
    return manifest.to_dict()


def _mutate(args: argparse.Namespace) -> dict[str, Any] | None:
    """Apply one state-changing command, save, and return what changed."""
    manifest = load_manifest(args.manifest)
    result: dict[str, Any] | None
    if args.command == "add":
        result = manifest.add_work_item(args.source, args.ref).to_dict()
        manifest.record_history("add", f"{result['id']} from {args.source}")
    elif args.command == "start-session":
        manifest.session_count += 1
        result = {"session_count": manifest.session_count}
    elif args.command == "advance":
        _require_active(manifest, args.item_id)
        manifest.advance(args.item_id)
        result = manifest._find_item(args.item_id).to_dict()
        where = f"{result['pipeline_stage']}/{result['pipeline_step']}"
        manifest.record_history("advance", f"{args.item_id} -> {where}")
    elif args.command == "fail":
        _require_active(manifest, args.item_id)
        manifest.fail_current_step(args.item_id, args.reason)
        result = manifest._find_item(args.item_id).to_dict()
        manifest.record_history("fail", f"{args.item_id}: {args.reason}")
    else:
        manifest.record_decision(args.item_id, args.step, args.chose, args.why)
        result = manifest._find_item(args.item_id).to_dict()
    save_manifest(manifest, args.manifest)
    return result


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Drive the egregore manifest")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="create the manifest")
    init.add_argument("--project-dir", default=".")
    init.add_argument("--prompt", action="append", default=[])
    init.add_argument("--issue", action="append", default=[], type=int)
    init.add_argument("--bounded", action="store_true")
    init.add_argument("--window", default="5h")

    add = sub.add_parser("add", help="append a work item")
    add.add_argument("--source", required=True, help="e.g. prompt, github-issue")
    add.add_argument("--ref", required=True)

    sub.add_parser("next", help="print the next work item to run, or null")
    sub.add_parser("start-session", help="increment session_count")

    for name in ("advance", "fail", "decide"):
        cmd = sub.add_parser(name)
        cmd.add_argument("item_id")
        if name == "fail":
            cmd.add_argument("--reason", required=True)
        if name == "decide":
            cmd.add_argument("--step", required=True)
            cmd.add_argument("--chose", required=True)
            cmd.add_argument("--why", required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one manifest command and print its result as JSON."""
    args = _parser().parse_args(argv)
    try:
        if args.command != "init":
            # The lock creates its directory, so a missing manifest is
            # reported before one is taken.
            args.manifest.stat()
        with file_lock(args.manifest):
            if args.command == "init":
                result: Any = _cmd_init(args)
            elif args.command == "next":
                result = _cmd_next(args)
            else:
                result = _mutate(args)
    except (FileNotFoundError, FileExistsError, KeyError, ValueError) as exc:
        print(f"manifest: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
