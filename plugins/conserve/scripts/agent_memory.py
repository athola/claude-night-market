#!/usr/bin/env python3
"""Three-tier agent memory and session routing.

Manages hot/warm/cold memory hierarchy for long-running
agents, and routes work to subagents or dedicated sessions
based on complexity.

Usage::

    agent_memory.py route AREA... [--codebase-wide]
    agent_memory.py init AGENT_DIR
    agent_memory.py hot-status AGENT_DIR

``route`` prints the routing decision. ``hot-status`` prints the hot-tier
line count against its limit and exits 1 when the tier is over it, which
is the last step of the session-end triage.
"""

from __future__ import annotations

import argparse
import enum
import sys
from pathlib import Path

HOT_TIER_LINE_LIMIT = 200
DEDICATED_SESSION_AREA_THRESHOLD = 4


class RoutingDecision(enum.Enum):
    """Where to route multi-area work."""

    SUBAGENT = "subagent"
    DEDICATED_SESSION = "dedicated_session"
    SEQUENTIAL = "sequential"


def _file_name(name: str) -> str:
    """Return ``name`` if it is one plain path component, else raise.

    Topic names are chosen by a model, and ``../x`` wrote outside the tier.
    """
    if not name or name in {".", ".."} or Path(name).name != name or "\\" in name:
        raise ValueError(f"{name!r} is not a plain file name")
    return name


class MemoryManager:
    """Manages three-tier memory for an agent.

    - Hot: memory.md (200-line limit, always loaded)
    - Warm: topics/*.md (loaded on demand)
    - Cold: archive/*.md (historical, searchable)
    """

    def __init__(self, agent_dir: Path) -> None:
        """Initialize with the agent's directory path."""
        self.agent_dir = agent_dir
        self.hot_path = agent_dir / "memory.md"
        self.warm_dir = agent_dir / "topics"
        self.cold_dir = agent_dir / "archive"

    def init(self) -> None:
        """Create the memory directory structure.

        Idempotent: safe to call multiple times.
        """
        self.agent_dir.mkdir(parents=True, exist_ok=True)
        self.warm_dir.mkdir(exist_ok=True)
        self.cold_dir.mkdir(exist_ok=True)
        if not self.hot_path.exists():
            self.hot_path.write_text("# Agent Memory (Hot Tier)\n")

    def hot_tier_line_count(self) -> int:
        """Return the number of lines in the hot-tier file."""
        if not self.hot_path.exists():
            return 0
        return len(self.hot_path.read_text().splitlines())

    def is_hot_tier_over_limit(self) -> bool:
        """Check if hot tier exceeds the 200-line limit."""
        return self.hot_tier_line_count() > HOT_TIER_LINE_LIMIT

    def write_warm_topic(self, topic_name: str, content: str) -> None:
        """Write or overwrite a warm-tier topic file.

        Args:
            topic_name: Name for the topic (becomes filename).
            content: Markdown content for the topic.

        """
        topic_path = self.warm_dir / f"{_file_name(topic_name)}.md"
        topic_path.write_text(content)

    def archive_to_cold(self, period: str, content: str) -> None:
        """Archive content to the cold tier.

        Args:
            period: Time period label (e.g., '2026-03').
            content: Markdown content to archive.

        """
        archive_path = self.cold_dir / f"{_file_name(period)}.md"
        # Append: a second archive in the same period must not erase the first.
        if archive_path.exists():
            content = f"{archive_path.read_text().rstrip()}\n\n{content}"
        archive_path.write_text(content)

    def list_warm_topics(self) -> list[str]:
        """List all warm-tier topic names (without .md extension)."""
        if not self.warm_dir.exists():
            return []
        return sorted(p.stem for p in self.warm_dir.glob("*.md"))


def decide_session_routing(
    files: list[str],
    areas: list[str],
    *,
    codebase_wide: bool = False,
) -> RoutingDecision:
    """Decide whether to use subagents or dedicated sessions.

    Args:
        files: List of file paths involved in the task.
        areas: List of codebase areas involved.
        codebase_wide: Whether this is a codebase-wide operation.

    Returns:
        RoutingDecision indicating the recommended approach.

    """
    if codebase_wide:
        return RoutingDecision.SEQUENTIAL

    if len(areas) >= DEDICATED_SESSION_AREA_THRESHOLD:
        return RoutingDecision.DEDICATED_SESSION

    return RoutingDecision.SUBAGENT


def main(argv: list[str] | None = None) -> int:
    """Run the routing decision or a memory-tier command."""
    parser = argparse.ArgumentParser(
        description="Three-tier agent memory and session routing."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    route = commands.add_parser("route", help="print where multi-area work goes")
    route.add_argument("areas", nargs="*", help="codebase areas the task touches")
    route.add_argument("--codebase-wide", action="store_true")
    for name in ("init", "hot-status"):
        commands.add_parser(name).add_argument("agent_dir", type=Path)
    args = parser.parse_args(argv)

    if args.command == "route":
        decision = decide_session_routing(
            [], args.areas, codebase_wide=args.codebase_wide
        )
        print(decision.value)
        return 0

    manager = MemoryManager(args.agent_dir)
    if args.command == "init":
        manager.init()
        print(f"initialized {args.agent_dir}")
        return 0

    count = manager.hot_tier_line_count()
    over = manager.is_hot_tier_over_limit()
    state = "over the limit" if over else "within the limit"
    print(f"hot tier: {count}/{HOT_TIER_LINE_LIMIT} lines, {state}")
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
