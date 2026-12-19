"""Hooks read valid JSON that is not an object as empty input.

The harness contract is a JSON object on stdin, but a hook that dies on
anything else exits 1 with a traceback on stderr instead of staying out
of the way. Sibling hooks already guard with isinstance(..., dict).
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / "hooks"


@pytest.mark.unit
@pytest.mark.parametrize(
    "hook",
    [
        "pre_compact_preserve.py",
        "tool_output_summarizer.py",
        "permission_request.py",
    ],
)
@pytest.mark.parametrize("payload", ["[]", '"x"', "1", "null"])
def test_non_object_json_exits_zero_without_a_traceback(
    hook: str, payload: str, tmp_path: Path
) -> None:
    """Each hook exits 0 and prints no traceback for a non-object payload."""
    result = subprocess.run(
        [sys.executable, str(HOOKS / hook)],
        input=payload,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.unit
@pytest.mark.parametrize("payload", ["[]", "null", "not json"])
def test_permission_request_makes_no_decision_on_unusable_input(
    payload: str, tmp_path: Path
) -> None:
    """Unusable input leaves the dialog to the user: no allow, no deny."""
    result = subprocess.run(
        [sys.executable, str(HOOKS / "permission_request.py")],
        input=payload,
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
        timeout=30,
        check=False,
    )
    assert json.loads(result.stdout) == {
        "hookSpecificOutput": {"hookEventName": "PermissionRequest"}
    }
