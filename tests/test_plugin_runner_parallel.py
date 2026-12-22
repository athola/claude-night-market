"""plugin_runner.sh runs plugins in parallel on request, and bounds each one.

Every runner records its outcome by appending to shell arrays, so a
background job must hand those entries back to the parent. Output is
replayed in plugin order, so a parallel log reads like a serial one.
"""

from __future__ import annotations

import os
import shutil
import signal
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


def _interrupt(
    tmp_path: Path, script: str, jobs: str, after: float, *, parent_term: bool = False
) -> tuple[str, float]:
    """Run ``script`` as its own process group and Ctrl-C that group.

    A terminal delivers SIGINT to its whole foreground process group, so
    the script, its subshells and its jobs all receive it, exactly as here.
    """
    shutil.copytree(ROOT / "scripts", tmp_path / "scripts")
    (tmp_path / "tt").mkdir()
    proc = subprocess.Popen(
        ["/bin/bash", "-c", script],
        cwd=tmp_path,
        env={
            "PATH": "/usr/bin:/bin",
            "PLUGIN_JOBS": jobs,
            "TMPDIR": str(tmp_path / "tt"),
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    start = time.monotonic()
    time.sleep(after)
    if parent_term:
        os.kill(proc.pid, signal.SIGTERM)
    else:
        os.killpg(proc.pid, signal.SIGINT)
    out, _ = proc.communicate(timeout=60)
    return out, time.monotonic() - start


@pytest.mark.skipif(shutil.which("timeout") is None, reason="needs timeout(1)")
@pytest.mark.parametrize("call", ["plugin_timeout sleep 8", "(plugin_timeout sleep 8)"])
def test_ctrl_c_stops_a_command_under_plugin_timeout(tmp_path: Path, call: str) -> None:
    """timeout(1) moves the command into a process group of its own.

    The terminal's SIGINT then reached only the shell, which saw its
    child finish normally and went on to the next plugin, so Ctrl-C did
    nothing to `make test` until the suite ran out.
    """
    script = f"""
    . scripts/logging.sh
    . scripts/plugin_runner.sh
    {call}
    echo continued
    """
    out, elapsed = _interrupt(tmp_path, script, "1", 1.0)
    assert "continued" not in out
    assert elapsed < 5


def test_ctrl_c_stops_a_timeout_that_ignores_sigint(tmp_path: Path) -> None:
    """A background job starts with SIGINT ignored, and timeout may keep it so.

    GNU timeout 9.4 installs its own INT handler and relays the signal. The
    one on the ubuntu-26.04 runner let the command run its full 8 seconds.
    This stand-in honors TERM alone, so the case runs on any machine.
    """
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake = fake_bin / "timeout"
    fake.write_text(
        "#!/bin/bash\n"
        "trap '' INT\n"
        "shift 2\n"
        '"$@" &\n'
        "child=$!\n"
        "trap 'kill -TERM \"$child\"; exit 143' TERM\n"
        'wait "$child"\n'
    )
    fake.chmod(0o755)
    script = f"""
    PATH={fake_bin}:$PATH
    . scripts/logging.sh
    . scripts/plugin_runner.sh
    plugin_timeout sleep 8
    echo continued
    """
    out, elapsed = _interrupt(tmp_path, script, "1", 1.0)
    assert "continued" not in out
    assert elapsed < 5


@pytest.mark.parametrize("parent_term", [False, True], ids=["ctrl-c", "term-to-runner"])
def test_ctrl_c_stops_parallel_jobs_and_removes_their_work_dir(
    tmp_path: Path, parent_term: bool
) -> None:
    """Background jobs start with SIGINT ignored.

    The parent exited on Ctrl-C while every job ran on, writing results
    for a run nobody would read, and the job directory stayed in TMPDIR.
    A TERM sent to the runner alone, as a hook timeout sends it, reaches
    no job unless the runner passes it on.
    """
    script = """
    . scripts/logging.sh
    . scripts/plugin_runner.sh
    PASSED_PLUGINS=(); SKIPPED_PLUGINS=(); FAILED_PLUGINS=()
    slow() { sleep 3; echo "late-${1}" >>late.log; }
    run_dirs slow a b
    """
    _, elapsed = _interrupt(tmp_path, script, "2", 1.0, parent_term=parent_term)
    assert elapsed < 3
    time.sleep(3)
    assert not (tmp_path / "late.log").exists()
    assert list((tmp_path / "tt").iterdir()) == []
