"""Cursor runs these hooks with Bash renamed to Shell.

Cursor maps the ``Bash`` matcher in hooks.json onto its ``Shell`` tool but
passes ``tool_name: "Shell"`` through to the hook body
(https://docs.grok.com/build/agents-window/hooks.md), and sends
``tool_output`` as a JSON string in place of ``tool_response``. Each hook
must treat a Shell payload exactly as the Bash one.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[3] / "hooks"


def _run(hook: str, payload: dict, env_overrides: dict) -> tuple[int, str]:
    env = os.environ.copy()
    env["IMBUE_PKG_REGISTRY_CHECK"] = "0"
    env.update(env_overrides)
    result = subprocess.run(
        [sys.executable, str(HOOKS / hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        env=env,
        check=False,
    )
    return result.returncode, result.stdout


def _payload(tool_name: str, command: str) -> dict:
    return {
        "tool_name": tool_name,
        "tool_input": {"command": command},
        "session_id": "cursor-parity",
    }


def _counter(state_dir: Path) -> float:
    files = list(state_dir.glob("vow_read_counter_*.json"))
    if not files:
        return 0.0
    text = files[0].read_text()
    return float(json.loads(text).get("count", 0)) if text else 0.0


@pytest.mark.unit
@pytest.mark.parametrize(
    ("hook", "command", "env"),
    [
        (
            "vow_no_ai_attribution.py",
            "git commit -m 'fix: thing\n\nCo-authored-by: Claude'",
            {"VOW_SHADOW_MODE": "0"},
        ),
        (
            "vow_no_emoji_commits.py",
            "git commit -m 'fix: thing \U0001f680'",
            {"VOW_SHADOW_MODE": "0"},
        ),
        (
            "guard_package_hallucination.py",
            "pip install reqeusts",
            {"VOW_SHADOW_MODE": "1"},
        ),
    ],
)
def test_shell_command_gets_the_bash_verdict(
    hook: str, command: str, env: dict
) -> None:
    bash = _run(hook, _payload("Bash", command), env)
    shell = _run(hook, _payload("Shell", command), env)
    assert bash[1].strip(), "the Bash case must produce a verdict to compare"
    assert shell == bash


@pytest.mark.unit
def test_shell_read_spends_the_read_budget_like_bash(tmp_path: Path) -> None:
    counts = {}
    for tool in ("Bash", "Shell"):
        state = tmp_path / tool
        state.mkdir()
        _run(
            "vow_bounded_reads.py",
            _payload(tool, "cat README.md"),
            {"IMBUE_STATE_DIR": str(state)},
        )
        counts[tool] = _counter(state)
    assert counts["Bash"] > 0
    assert counts["Shell"] == counts["Bash"]


@pytest.mark.unit
def test_shell_command_without_a_diff_keeps_the_read_count(tmp_path: Path) -> None:
    """Cursor reports no changed files, so a Shell call resets nothing.

    Before the fix every Shell call missed the Bash guard and zeroed the
    budget, so under Cursor the vow never fired.
    """
    counts = {}
    for tool in ("Bash", "Shell"):
        state = tmp_path / tool
        state.mkdir()
        env = {"IMBUE_STATE_DIR": str(state)}
        _run("vow_bounded_reads.py", _payload(tool, "cat README.md"), env)
        post = _payload(tool, "ls")
        if tool == "Shell":
            post["tool_output"] = json.dumps({"exitCode": 0, "stdout": "a\nb"})
        else:
            post["tool_response"] = {"stdout": "a\nb", "stderr": ""}
        _run("vow_bounded_reads_reset.py", post, env)
        counts[tool] = _counter(state)
    assert counts["Bash"] > 0
    assert counts["Shell"] == counts["Bash"]
