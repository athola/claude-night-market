#!/usr/bin/env python3
"""Time every registered plugin hook and print a markdown table.

    python3 scripts/benchmark_hooks.py [--runs 5]

Each hook gets a payload for its event, in a throwaway git repository and
home directory, so nothing reaches the user's own files. The figure is the
median of the runs after one warm-up. Targets are the ones in
plugins/abstract/skills/hook-authoring/modules/performance-guidelines.md,
and our own for an event that it does not list.

A slow hook does not change the exit status, because a time depends on the
machine. A hook that fails or hangs is marked, and the exit status is 1.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

#: Milliseconds. The guidelines list no target for SessionStart, SessionEnd
#: and Setup, which run once a session or less. Two seconds is ours.
TARGETS_MS = {
    "PreToolUse": 100,
    "PostToolUse": 500,
    "UserPromptSubmit": 200,
    "Stop": 2000,
    "SessionStart": 2000,
    "SessionEnd": 2000,
    "Setup": 2000,
    "PreCompact": 1000,
}
#: Ours, for the events that neither the guidelines nor the table above list.
DEFAULT_TARGET_MS = 1000
HANG_S = 60
#: Not passed on. A hook must not act on GitHub or in this session.
PRIVATE = ("GIT_", "GH_", "GITHUB_", "CLAUDE")
#: 2 is how a hook blocks.
OK_STATUSES = (0, 2)

#: The input of the tools that the matchers name.
TOOLS: dict[str, dict[str, str]] = {
    "Bash": {"command": "git status"},
    "Write": {"file_path": "notes.md", "content": "text\n"},
    "Skill": {"skill": "imbue:proof-of-work"},
    "WebFetch": {"url": "https://example.com", "prompt": "summarize"},
    "Agent": {"subagent_type": "Explore", "prompt": "find the config"},
    "Read": {"file_path": "README.md"},
    "TaskCreate": {"subject": "task"},
    "mcp__github__create_issue": {"title": "t", "body": "b"},
}


def registered(root: Path = ROOT) -> list[dict[str, Any]]:
    """Return each distinct hook command with its event, matcher and timeout."""
    found: dict[tuple[str, str, str], dict[str, Any]] = {}
    for path in sorted(root.glob("plugins/*/hooks/hooks.json")):
        events = json.loads(path.read_text(encoding="utf-8"))["hooks"]
        for event, groups in events.items():
            for group in groups:
                for hook in group["hooks"]:
                    if hook.get("type") != "command":
                        continue
                    row = {
                        "plugin": path.parents[1].name,
                        "root": path.parents[1],
                        "event": event,
                        "matcher": group.get("matcher", ""),
                        **hook,
                    }
                    found.setdefault((row["plugin"], event, hook["command"]), row)
    return list(found.values())


def payload(row: dict[str, Any], cwd: Path) -> dict[str, Any]:
    """Return the JSON that Claude Code would send for this hook's event."""
    event = row["event"]
    data: dict[str, Any] = {
        "session_id": "benchmark",
        "transcript_path": str(cwd / "transcript.jsonl"),
        "cwd": str(cwd),
        "hook_event_name": event,
    }
    if event == "UserPromptSubmit":
        data["prompt"] = "add a feature"
    elif event == "SessionStart":
        data["source"] = "startup"
    elif "Tool" in event or event.startswith(("Permission", "PreSkill")):
        words = row["matcher"]
        tool = next((name for name in TOOLS if name in words), "Bash")
        if words.startswith("mcp__"):
            tool = "mcp__github__create_issue"
        data.update(tool_name=tool, tool_input=TOOLS[tool], tool_response="ok")
    return data


def make_workspace(work: Path) -> None:
    """Create a home directory, and a repository on a branch with changes.

    One change is not committed. imbue's scope guard reuses its diff on a
    clean tree, and the diff is most of its work.
    """
    (work / "home" / ".claude").mkdir(parents=True)
    repo = work / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("start\n", encoding="utf-8")
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
    }

    def git(*args: str) -> None:
        identity = ["-c", "user.name=b", "-c", "user.email=b@example.com"]
        subprocess.run(["git", *identity, *args], cwd=repo, env=env, check=True)

    git("init", "-q", "-b", "main")
    git("add", ".")
    git("commit", "-qm", "base")
    git("checkout", "-qb", "feature")
    for number in range(20):
        text = "line\n" * 150
        (repo / f"module{number}.py").write_text(text, encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "work")
    (repo / "README.md").write_text("edited\n", encoding="utf-8")


def measure(row: dict[str, Any], runs: int, work: Path) -> float | None:
    """Return the median run time in milliseconds, or None if a run failed."""
    repo, home = work / "repo", work / "home"
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith(PRIVATE)},
        "HOME": str(home),
        "CLAUDE_CONFIG_DIR": str(home / ".claude"),
        "CLAUDE_PLUGIN_ROOT": str(row["root"]),
        "CLAUDE_PLUGIN_DATA": str(home / ".claude/plugins/data" / row["plugin"]),
        "CLAUDE_PROJECT_DIR": str(repo),
        "CLAUDE_NO_NOTIFICATIONS": "1",
        "SCOPE_GUARD_CACHE_TTL": "0",  # measure the branch, not the cache
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_STATE_HOME": str(home / ".state"),
    }
    text = json.dumps(payload(row, repo))
    times = []
    for _ in range(runs + 1):
        start = time.perf_counter()
        try:
            done = subprocess.run(
                ["/bin/bash", "-c", row["command"]],
                input=text,
                text=True,
                capture_output=True,
                cwd=repo,
                env=env,
                timeout=HANG_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return None
        if done.returncode not in OK_STATUSES:
            return None
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times[1:])


def script_name(command: str) -> str:
    """Return the file name of the script in a hook command."""
    words = command.replace('"', " ").split()
    return next((Path(w).name for w in words if w.endswith((".py", ".sh"))), command)


def target_ms(row: dict[str, Any]) -> int:
    """Return the target for a hook's event."""
    return TARGETS_MS.get(row["event"], DEFAULT_TARGET_MS)


def table_row(row: dict[str, Any]) -> str:
    """Return the markdown row for a measured hook."""
    target = target_ms(row)
    if row["ms"] is None:
        median = "failed"
    else:
        median = f"{row['ms']:.0f} ms" + (" (over)" if row["ms"] > target else "")
    limit = f"{row.get('timeout', 'default')}s" + (
        ", async" if row.get("async") else ""
    )
    name = f"{row['plugin']}/{script_name(row['command'])}"
    return f"| {row['event']} | {name} | {median} | {target} ms | {limit} |"


def main(argv: list[str] | None = None) -> int:
    """Print one row for each hook, slowest first within its event."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args(argv)
    rows = registered()
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        make_workspace(work)
        for row in rows:
            row["ms"] = measure(row, args.runs, work)
    rows.sort(key=lambda r: (r["event"], -(r["ms"] or 0)))
    print("| Event | Hook | Median | Target | Timeout |")
    print("|-------|------|--------|--------|---------|")
    for row in rows:
        print(table_row(row))
    failed = sum(row["ms"] is None for row in rows)
    slow = sum((row["ms"] or 0) > target_ms(row) for row in rows)
    print(f"\n{len(rows)} hooks, {slow} over target, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
