#!/usr/bin/env python3
"""Time every registered plugin hook and print a markdown table.

    python3 scripts/benchmark_hooks.py [--runs 5]

Each hook gets a payload for its event, in a throwaway git repository and
home directory, so nothing reaches the user's own files. The figure is the
median of the runs after one warm-up. Targets are the ones in
plugins/abstract/skills/hook-authoring/modules/performance-guidelines.md.

Exit status is 0: a time depends on the machine, and a gate on it would
flake.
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

#: Milliseconds. SessionStart, SessionEnd and Setup have no published
#: target. Two seconds is the one docs/performance/hooks.md has used.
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
DEFAULT_TARGET_MS = 1000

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
    """Create a home directory, and a repository on a branch with changes."""
    (work / "home" / ".claude").mkdir(parents=True)
    repo = work / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("start\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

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


def measure(row: dict[str, Any], runs: int, work: Path) -> float:
    """Return the median run time in milliseconds."""
    repo, home = work / "repo", work / "home"
    env = {
        **{k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "CLAUDE"))},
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
        subprocess.run(
            ["/bin/bash", "-c", row["command"]],
            input=text,
            text=True,
            capture_output=True,
            cwd=repo,
            env=env,
            timeout=60,
            check=False,
        )
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times[1:])


def script_name(command: str) -> str:
    """Return the file name of the script in a hook command."""
    words = command.replace('"', " ").split()
    return next((Path(w).name for w in words if w.endswith((".py", ".sh"))), command)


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
    rows.sort(key=lambda r: (r["event"], -r["ms"]))
    print("| Event | Hook | Median | Target | Timeout |")
    print("|-------|------|--------|--------|---------|")
    slow = 0
    for row in rows:
        target = TARGETS_MS.get(row["event"], DEFAULT_TARGET_MS)
        slow += row["ms"] > target
        mark = " (over)" if row["ms"] > target else ""
        limit = f"{row.get('timeout', 'default')}s" + (
            ", async" if row.get("async") else ""
        )
        print(
            f"| {row['event']} | {row['plugin']}/{script_name(row['command'])} "
            f"| {row['ms']:.0f} ms{mark} | {target} ms | {limit} |"
        )
    print(f"\n{len(rows)} hooks, {slow} over target.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
