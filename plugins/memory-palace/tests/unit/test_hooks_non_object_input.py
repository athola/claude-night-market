"""Hooks read valid JSON that is not an object as empty input.

The harness contract is a JSON object on stdin, but a hook that dies on
anything else exits 1 with a traceback on stderr instead of staying out
of the way. The conserve hooks were fixed first; these are the siblings a sweep
of every hook with [], "x", 1 and null found failing the same way.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[2] / "hooks"


@pytest.mark.unit
@pytest.mark.parametrize(
    "hook",
    [
        "research_interceptor.py",
        "local_doc_processor.py",
        "session_lifecycle.py",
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
