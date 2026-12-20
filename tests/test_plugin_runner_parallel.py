"""plugin_runner.sh runs plugins in parallel on request, and bounds each one.

Every runner records its outcome by appending to shell arrays, so a
background job must hand those entries back to the parent. Output is
replayed in plugin order, so a parallel log reads like a serial one.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

_HARNESS = """
set -euo pipefail
. scripts/logging.sh
. scripts/plugin_runner.sh
PASSED_PLUGINS=(); SKIPPED_PLUGINS=(); FAILED_PLUGINS=()
fake() {
  local name="${1%/}"; name="${name##*/}"
  echo "out-${name}"
  sleep 0.4
  case "${name}" in
    bad) FAILED_PLUGINS+=("${name}"); return 1 ;;
    none) SKIPPED_PLUGINS+=("${name}") ;;
    *) PASSED_PLUGINS+=("${name}") ;;
  esac
}
mkdir -p plugins/a plugins/bad plugins/none
run_named_plugins fake a bad none
echo "P=${PASSED_PLUGINS[*]} F=${FAILED_PLUGINS[*]} S=${SKIPPED_PLUGINS[*]}"
"""


def _run(tmp_path: Path, script: str, jobs: str) -> tuple[str, float]:
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    start = time.monotonic()
    result = subprocess.run(
        ["/bin/bash", "-c", script],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", "PLUGIN_JOBS": jobs},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout + result.stderr, time.monotonic() - start


@pytest.mark.parametrize("jobs", ["1", "3"])
def test_outcomes_and_output_order_match_a_serial_run(
    jobs: str, tmp_path: Path
) -> None:
    out, _ = _run(tmp_path, _HARNESS, jobs)
    assert "P=a F=bad S=none" in out
    lines = [line for line in out.splitlines() if line.startswith("out-")]
    assert lines == ["out-a", "out-bad", "out-none"]


def test_jobs_run_concurrently(tmp_path: Path) -> None:
    """Three 0.4 s plugins take about 1.2 s in series and 0.4 s at once."""
    _, elapsed = _run(tmp_path, _HARNESS, "3")
    assert elapsed < 1.0


@pytest.mark.skipif(shutil.which("timeout") is None, reason="needs timeout(1)")
def test_plugin_timeout_stops_a_hung_command(tmp_path: Path) -> None:
    script = """
    . scripts/logging.sh
    . scripts/plugin_runner.sh
    rc=0
    PLUGIN_TIMEOUT_S=1 plugin_timeout sleep 30 || rc=$?
    echo "rc=${rc}"
    """
    out, elapsed = _run(tmp_path, script, "1")
    assert "rc=124" in out
    assert elapsed < 10
