"""run-plugin-tests.sh judges coverage freshness by existence, not by mtime.

Twice in session 9c69433b, and once more on 2026-12-20, the check said no
``.coverage`` was written while the suite had just passed with coverage
output. On 2026-12-21 it went the other way and accepted data a run never
wrote. An earlier version of this file made the failure print both mtimes
to find the cause. The cause was the wall clock: WSL2 resyncs with its host,
and realtime was measured moving 2.9 s against the monotonic clock in 20 s,
so an mtime comparison between two writes can order them either way.

The runner now deletes ``.coverage`` before ``make test`` and requires it to
exist afterward. These tests run ``enforce_coverage_threshold`` alone; the
end-to-end cases are in ``tests/unit/test_run_plugin_tests.py``.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "run-plugin-tests.sh"


def _check(plugin_dir: Path, bin_dir: Path) -> subprocess.CompletedProcess[str]:
    """Run the script's enforce_coverage_threshold alone, with a stub uv."""
    function = re.search(
        r"^enforce_coverage_threshold\(\) \{.*?^\}\n",
        SCRIPT.read_text(),
        re.S | re.M,
    )
    assert function, "run-plugin-tests.sh must define enforce_coverage_threshold"
    uv = bin_dir / "uv"
    uv.write_text('#!/bin/sh\necho "report ran: $*"\n')
    uv.chmod(0o755)
    program = 'log() { [ "$1" = 5 ] && shift; echo "$*"; }\nWITHOUT_GIT_ENV=env\n'
    program += function.group(0)
    program += f'enforce_coverage_threshold "{plugin_dir}" 80\n'
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}
    return subprocess.run(
        ["bash", "-c", program], capture_output=True, text=True, env=env, check=False
    )


def test_a_missing_coverage_file_is_rejected_and_named(tmp_path: Path) -> None:
    """GIVEN no .coverage WHEN the check runs THEN it fails naming the path."""
    plugin = tmp_path / "plugin"
    plugin.mkdir()

    result = _check(plugin, tmp_path)

    assert result.returncode == 1
    assert f"no {plugin}/.coverage written by this run" in result.stdout
    assert "report ran" not in result.stdout


def test_an_old_timestamp_does_not_reject_existing_data(tmp_path: Path) -> None:
    """GIVEN a .coverage stamped in 2001 WHEN the check runs THEN it reports.

    The caller deleted any earlier file, so one that exists was written by
    this run, whatever the clock stamped on it.
    """
    plugin = tmp_path / "plugin"
    plugin.mkdir()
    coverage = plugin / ".coverage"
    coverage.write_text("")
    os.utime(coverage, (1_000_000_000, 1_000_000_000))

    result = _check(plugin, tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert "report ran: run coverage report --fail-under=80" in result.stdout
