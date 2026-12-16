"""A stale-coverage failure in run-plugin-tests.sh reports its timestamps.

Twice in session 9c69433b the check said no ``.coverage`` was written
while the suite had just passed with coverage output, and a re-run
passed. Neither a same-tick mtime nor an overlapping run fits both
cases, so the failure has to carry the evidence: the mtime of the
``.coverage`` it rejected, or that there was none, and the marker's.
"""

from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "run-plugin-tests.sh"


def _check(plugin_dir: Path, marker: Path) -> subprocess.CompletedProcess[str]:
    """Run the script's enforce_coverage_threshold alone, with a stub log."""
    function = re.search(
        r"^_mtime\(\) \{.*?^enforce_coverage_threshold\(\) \{.*?^\}\n",
        SCRIPT.read_text(),
        re.S | re.M,
    )
    assert function, (
        "run-plugin-tests.sh must define _mtime, then enforce_coverage_threshold"
    )
    program = 'log() { [ "$1" = 5 ] && shift; echo "$*"; }\n' + function.group(0)
    program += f'enforce_coverage_threshold "{plugin_dir}" 80 "{marker}"\n'
    return subprocess.run(
        ["bash", "-c", program], capture_output=True, text=True, check=False
    )


def test_an_older_coverage_file_is_rejected_with_both_mtimes(tmp_path: Path) -> None:
    coverage = tmp_path / ".coverage"
    coverage.write_text("")
    os.utime(coverage, (1_000_000_000, 1_000_000_000))
    marker = tmp_path / "marker"
    marker.write_text("")

    result = _check(tmp_path, marker)

    assert result.returncode == 1
    assert "no " in result.stdout
    assert time.strftime("%Y-%m-%d", time.localtime(1_000_000_000)) in result.stdout
    assert f"marker {marker}" in result.stdout


def test_a_missing_coverage_file_says_so(tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    marker.write_text("")

    result = _check(tmp_path, marker)

    assert result.returncode == 1
    assert ".coverage absent" in result.stdout
