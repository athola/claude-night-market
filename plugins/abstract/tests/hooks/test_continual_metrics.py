"""Integration test for continual metrics in dual-hook system."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Anchored to this file rather than the working directory. As CWD-relative
# paths these resolved only when pytest happened to be invoked from the repo
# root, so running the plugin's own suite (which is how CI runs it) skipped
# this test every time instead of failing or passing.
HOOKS_DIR = Path(__file__).resolve().parents[2] / "hooks"
PRE_HOOK = HOOKS_DIR / "pre_skill_execution.py"
POST_HOOK = HOOKS_DIR / "skill_execution_logger.py"


def run_pre_hook(skill_ref: str) -> bool:
    """Run PreToolUse hook; True when it exited cleanly and printed nothing.

    The hook prints nothing unless ABSTRACT_SKILL_ADVICE=1, so the
    invocation state it writes is the only thing the logger reads.
    """
    pre_env = {
        "CLAUDE_TOOL_NAME": "Skill",
        "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
        "CLAUDE_SESSION_ID": "test-session",
    }
    result = subprocess.run(
        [sys.executable, str(PRE_HOOK)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, **pre_env},
    )
    if result.returncode != 0:
        print(f"✗ PreToolUse failed: {result.stderr}")
        return False
    return result.stdout.strip() == ""


def run_post_hook(skill_ref: str, iteration: int) -> dict | None:
    """Run PostToolUse hook and return output."""
    # Alternate success/failure based on iteration
    tool_output = "Error: validation failed" if iteration % 2 == 0 else "Success"
    post_env = {
        "CLAUDE_TOOL_NAME": "Skill",
        "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
        "CLAUDE_TOOL_OUTPUT": tool_output,
        "CLAUDE_SESSION_ID": "test-session",
        "CLAUDE_HOOK_EVENT_NAME": (
            "PostToolUseFailure" if tool_output.startswith("Error") else "PostToolUse"
        ),
    }
    result = subprocess.run(
        [sys.executable, str(POST_HOOK)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, **post_env},
    )
    if result.returncode != 0:
        print(f"✗ PostToolUse failed: {result.stderr}")
        return None
    if result.stdout.strip():
        return json.loads(result.stdout)
    # A PostToolUseFailure run logs its entry and prints nothing.
    return {"hookSpecificOutput": _latest_log_entry()}


def _latest_log_entry() -> dict:
    home = Path(os.environ["CLAUDE_HOME"])
    newest = max((home / "skills" / "logs").rglob("*.jsonl"), key=os.path.getmtime)
    return json.loads(newest.read_text().strip().splitlines()[-1])


def print_metrics(metrics: dict) -> None:
    """Print continual metrics summary."""
    print("  Continual Metrics:")
    print(f"    - Execution count: {metrics['execution_count']}")
    print(f"    - Average accuracy: {metrics['average_accuracy']:.2f}")
    print(f"    - Worst-case accuracy: {metrics['worst_case_accuracy']:.2f}")
    print(f"    - Stability gap: {metrics['stability_gap']:.2f}")


def verify_log_file(log_dir: Path) -> bool:
    """Verify log file exists and has valid entries."""
    # Each file is named for the UTC date at write time, so a run that
    # straddles midnight UTC writes two.
    # Reading every file in name order (ISO dates sort chronologically)
    # keeps the entries in write order on any day.
    log_files = sorted(log_dir.glob("*.jsonl"))
    if not log_files:
        print(f"✗ No log file under {log_dir}")
        return False

    print(f"✓ Log files: {log_files}")

    lines = [line for f in log_files for line in f.read_text().splitlines()]

    print(f"✓ Log entries: {len(lines)}")

    last_entry = json.loads(lines[-1])
    if "continual_metrics" not in last_entry:
        print("✗ Last entry missing continual_metrics")
        return False

    metrics = last_entry["continual_metrics"]
    print("✓ Last entry has continual metrics:")
    print(f"    - Stability gap: {metrics['stability_gap']:.2f}")
    print(f"    - Worst-case: {metrics['worst_case_accuracy']:.2f}")
    print(f"    - Average: {metrics['average_accuracy']:.2f}")

    if metrics["stability_gap"] > 0:
        print(f"\n SUCCESS: Stability gap detected: {metrics['stability_gap']:.2f}")
        return True

    print("\n WARNING: Expected stability gap > 0")
    return False


@pytest.mark.integration
def test_full_dual_hook_with_metrics(isolate_claude_home: Path) -> None:
    """Test PreToolUse + PostToolUse with continual metrics calculation.

    The log directory is resolved from the ``isolate_claude_home`` fixture
    rather than ``Path.home()``. That fixture exports ``CLAUDE_HOME`` so the
    hook subprocesses write into an isolated tree, and the hook honours it,
    so an assertion anchored on the real ``~/.claude`` reads a directory
    nothing in this test ever writes to. It then passes or fails on whether
    an unrelated log happens to exist for today's UTC date, which is how it
    passed until the real store's newest file aged past midnight.
    """
    assert PRE_HOOK.exists(), f"hook missing at {PRE_HOOK}"

    print("Testing Dual-Hook Continual Metrics System")
    print("=" * 70)

    skill_ref = "abstract:skill-auditor"
    log_dir = isolate_claude_home / "skills" / "logs" / "abstract" / "skill-auditor"

    # Seven runs: more than one five-run window, so the gap is measurable.
    for i in range(7):
        print(f"\n--- Iteration {i + 1}/7 ---")

        assert run_pre_hook(skill_ref), f"PreToolUse hook failed on iteration {i + 1}"

        post_output = run_post_hook(skill_ref, i)
        assert post_output, f"PostToolUse hook failed on iteration {i + 1}"

        duration = post_output["hookSpecificOutput"]["duration_ms"]
        outcome = post_output["hookSpecificOutput"]["outcome"]
        print(f"PostToolUse: {outcome}, {duration}ms")

        metrics = post_output["hookSpecificOutput"].get("continual_metrics")
        if metrics:
            print_metrics(metrics)
        else:
            print("  ✗ No continual metrics!")

    print("\n" + "=" * 70)
    print("Verification:")
    assert verify_log_file(log_dir), "Log file verification failed"


if __name__ == "__main__":
    test_full_dual_hook_with_metrics()
    print("All checks passed.")
    sys.exit(0)
