"""A Read the doc hook ignores must not pay for its dependencies.

local_doc_processor runs after every Read. Most reads are source files,
which it skips on the extension check, so the YAML, safety and graph
modules it needs for documents should load only once a read qualifies.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HOOKS = Path(__file__).resolve().parents[2] / "hooks"


def _imported_modules(hook: str, payload: dict) -> set[str]:
    result = subprocess.run(
        [sys.executable, "-X", "importtime", str(HOOKS / hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        cwd=HOOKS,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    return {
        line.rsplit("|", 1)[1].strip()
        for line in result.stderr.splitlines()
        if line.startswith("import time:") and "|" in line
    }


def test_a_source_file_read_loads_no_hook_dependencies() -> None:
    modules = _imported_modules(
        "local_doc_processor.py",
        {"tool_name": "Read", "tool_input": {"file_path": "/repo/app.py"}},
    )
    loaded = {
        m for m in modules if m.split(".")[0] in {"shared", "memory_palace", "yaml"}
    }
    assert loaded == set()


def test_every_lazy_shared_export_resolves() -> None:
    """The lazy package keeps its public names: each one still imports."""
    if str(HOOKS) not in sys.path:
        sys.path.insert(0, str(HOOKS))
    shared = __import__("shared")
    assert sorted(shared.__all__) == sorted(shared._EXPORTS)
    for name in shared.__all__:
        assert getattr(shared, name) is not None, name
