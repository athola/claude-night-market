"""The clawhub publish scripts report what happened, on any checkout path.

- clawhub-batch-publish exited 0 when every publish in a batch failed.
- Its "0 ok" check also matched "10 ok".
- A progress file from a previous release was reused, so a new release
  published nothing.
- clawhub-submit pasted the repo path into Python source, which broke
  on an apostrophe.
- It used `grep -P`, which macOS grep lacks.
- clawhub-cron never reclaimed a lock left by a killed run, so it skipped
  every hour forever.

Every run happens in a sandbox copy with npx, clawhub and crontab shimmed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ("clawhub-batch-publish.sh", "clawhub-submit.sh", "clawhub-cron.sh")


def _sandbox(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    (repo / "scripts").mkdir(parents=True)
    # The scripts source their logging library from their own directory.
    for script in (*SCRIPTS, "logging.sh"):
        shutil.copy2(ROOT / "scripts" / script, repo / "scripts" / script)
    plugin_json = repo / "plugins" / "abstract" / ".claude-plugin" / "plugin.json"
    plugin_json.parent.mkdir(parents=True)
    plugin_json.write_text(json.dumps({"version": "1.10.0"}))
    return repo


def _skills(repo: Path, count: int) -> None:
    export = repo / "clawhub"
    export.mkdir(exist_ok=True)
    slugs = [f"skill-{i}" for i in range(count)]
    for slug in slugs:
        (export / slug).mkdir()
    (export / "manifest.json").write_text(
        json.dumps({"total_exported": count, "skills": [{"slug": s} for s in slugs]})
    )


def _shims(tmp_path: Path, **scripts: str) -> Path:
    shim_dir = tmp_path / "shims"
    shim_dir.mkdir(exist_ok=True)
    for name, body in scripts.items():
        shim = shim_dir / name
        shim.write_text(f"#!/bin/sh\n{body}\n")
        shim.chmod(0o755)
    return shim_dir


def _run(repo: Path, script: str, shim_dir: Path, *args: str, **env: str):
    return subprocess.run(
        ["/bin/bash", str(repo / "scripts" / script), *args],
        cwd=repo,
        env={
            **os.environ,
            "PATH": f"{shim_dir}:{os.environ['PATH']}",
            "HOME": str(repo.parent),
            **env,
        },
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_a_batch_where_every_publish_fails_exits_nonzero(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    _skills(repo, 2)
    shims = _shims(tmp_path, npx="echo auth error >&2; exit 1")
    result = _run(repo, "clawhub-batch-publish.sh", shims)
    assert "0 ok, 2 fail" in result.stdout
    assert result.returncode != 0


def test_ten_published_is_not_read_as_zero(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    _skills(repo, 10)
    shims = _shims(tmp_path, npx="exit 0")
    result = _run(repo, "clawhub-batch-publish.sh", shims, "--batch-size", "10")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "10 ok, 0 fail" in result.stdout
    assert "No skills published" not in result.stdout


def test_a_progress_file_from_another_release_is_restarted(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    _skills(repo, 2)
    progress = repo / ".egregore" / "clawhub-progress.json"
    progress.parent.mkdir()
    progress.write_text(
        json.dumps(
            {
                "version": "1.9.0",
                "total": 2,
                "published": ["skill-0", "skill-1"],
                "failed": [],
                "pending": [],
                "batches_completed": 1,
            }
        )
    )
    shims = _shims(tmp_path, npx="exit 0")
    result = _run(repo, "clawhub-batch-publish.sh", shims)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "2 ok, 0 fail" in result.stdout
    assert json.loads(progress.read_text())["version"] == "1.10.0"


def test_submit_handles_an_apostrophe_path_and_bsd_grep(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path, "o'brien repo")
    _skills(repo, 0)
    shims = _shims(tmp_path, clawhub='[ "$1" = whoami ] && echo "✔ alice"')
    result = _run(repo, "clawhub-submit.sh", shims)
    assert "Auto-detected version: v1.10.0" in result.stdout, result.stderr
    assert "Authenticated as: alice\n" in result.stdout
    assert "Skills to publish: 0" in result.stdout


def test_cron_reclaims_a_lock_left_by_a_killed_run(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    (repo / "scripts" / "clawhub-submit.sh").write_text("exit 1\n")
    lock = repo / ".clawhub-sync.lock"
    lock.mkdir()
    three_hours_ago = time.time() - 3 * 3600
    os.utime(lock, (three_hours_ago, three_hours_ago))
    log = tmp_path / "sync.log"
    shims = _shims(tmp_path, crontab="exit 0")
    result = _run(repo, "clawhub-cron.sh", shims, CLAWHUB_SYNC_LOG=str(log))
    assert result.returncode == 0, result.stderr
    text = log.read_text()
    assert "skipping" not in text
    assert "Will retry next hour" in text
    assert not lock.exists()


def test_cron_still_skips_while_a_recent_run_holds_the_lock(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    (repo / ".clawhub-sync.lock").mkdir()
    log = tmp_path / "sync.log"
    shims = _shims(tmp_path, crontab="exit 0")
    _run(repo, "clawhub-cron.sh", shims, CLAWHUB_SYNC_LOG=str(log))
    assert "skipping" in log.read_text()


def test_submit_reports_a_failed_package_publish_as_a_failure(
    tmp_path: Path,
) -> None:
    repo = _sandbox(tmp_path)
    _skills(repo, 1)
    shims = _shims(
        tmp_path,
        clawhub=(
            'case "$1 $2" in\n'
            '  "whoami "*) echo "✔ alice" ;;\n'
            '  "package publish") echo "package scope not claimed" >&2; exit 1 ;;\n'
            "  *) exit 0 ;;\n"
            "esac"
        ),
    )
    result = _run(repo, "clawhub-submit.sh", shims)
    assert result.returncode != 0, result.stdout
    assert "Status:  complete" not in result.stdout
    assert "package scope not claimed" in result.stdout + result.stderr


@pytest.mark.parametrize("flag", ["--dry-run", "--status"])
def test_read_only_modes_leave_the_progress_file_alone(
    tmp_path: Path, flag: str
) -> None:
    """--dry-run said "no state changes" yet restarted another release's record."""
    repo = _sandbox(tmp_path)
    _skills(repo, 2)
    progress = repo / ".egregore" / "clawhub-progress.json"
    progress.parent.mkdir()
    progress.write_text(
        json.dumps(
            {
                "version": "1.9.0",
                "total": 2,
                "published": ["skill-0"],
                "failed": [],
                "pending": ["skill-1"],
                "batches_completed": 1,
            }
        )
    )
    before = progress.read_bytes()
    shims = _shims(tmp_path, npx="exit 0")

    result = _run(repo, "clawhub-batch-publish.sh", shims, flag)

    assert result.returncode == 0, result.stdout + result.stderr
    assert progress.read_bytes() == before


@pytest.mark.parametrize("flag", [None, "--status", "--dry-run"])
def test_a_corrupt_progress_file_is_reported_not_restarted(
    tmp_path: Path, flag: str | None
) -> None:
    """A parse failure read as "another release", and a restart lost `published`."""
    repo = _sandbox(tmp_path)
    _skills(repo, 2)
    progress = repo / ".egregore" / "clawhub-progress.json"
    progress.parent.mkdir()
    progress.write_text('{"version": "1.10.0", "published": ["skill-0"')
    before = progress.read_bytes()
    args = (flag,) if flag else ()

    result = _run(
        repo, "clawhub-batch-publish.sh", _shims(tmp_path, npx="exit 0"), *args
    )

    assert result.returncode != 0
    assert progress.read_bytes() == before
    assert "[ERROR]" in result.stderr
    assert str(progress) in result.stderr


def test_the_batch_publisher_writes_unbuffered_behind_tee() -> None:
    """Piped to tee, a buffered python3 holds every line until it exits."""
    source = (ROOT / "scripts" / "clawhub-batch-publish.sh").read_text()
    body = source.split("publish_batch() {", 1)[1].split("\n}\n", 1)[0]
    assert "python3 -u -c" in body


def test_a_non_numeric_batch_size_is_refused(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    _skills(repo, 2)
    result = _run(
        repo,
        "clawhub-batch-publish.sh",
        _shims(tmp_path, npx="exit 0"),
        "--batch-size",
        "ten",
    )
    assert result.returncode != 0
    assert "Traceback" not in result.stderr


def test_cron_never_writes_an_empty_table_when_crontab_l_fails(tmp_path: Path) -> None:
    """A transient `crontab -l` failure piped nothing into `crontab -`."""
    repo = _sandbox(tmp_path)
    (repo / "scripts" / "clawhub-submit.sh").write_text("exit 0\n")
    calls = tmp_path / "crontab.calls"
    shims = _shims(
        tmp_path,
        crontab=f'echo "$*" >> "{calls}"; case "$1" in -l) exit 1 ;; esac; exit 0',
    )
    result = _run(
        repo, "clawhub-cron.sh", shims, CLAWHUB_SYNC_LOG=str(tmp_path / "s.log")
    )
    assert result.returncode == 0, result.stderr
    assert calls.read_text().split() == ["-l"]


def _add_plugin(repo: Path, name: str) -> None:
    manifest = repo / "plugins" / name / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"name": name, "version": "1.10.0"}))


def _recording_clawhub(tmp_path: Path, package_reply: str) -> Path:
    log = tmp_path / "calls.log"
    return _shims(
        tmp_path,
        clawhub=(
            f'printf "%s\\n" "$*" >> "{log}"\n'
            'case "$1 $2" in\n'
            '  "whoami "*) echo "✔ alice" ;;\n'
            f'  "package publish") {package_reply} ;;\n'
            "  *) exit 0 ;;\n"
            "esac"
        ),
    )


def test_submit_publishes_each_plugin_as_its_own_bundle_package(
    tmp_path: Path,
) -> None:
    # ClawHub accepts a bundle only with exactly one .claude-plugin/plugin.json
    # at its root, and the repo root holds a marketplace of many plugins.
    repo = _sandbox(tmp_path)
    _add_plugin(repo, "sanctum")
    _skills(repo, 1)
    shims = _recording_clawhub(tmp_path, "exit 0")
    result = _run(repo, "clawhub-submit.sh", shims)
    assert result.returncode == 0, result.stdout + result.stderr
    calls = [
        line
        for line in (tmp_path / "calls.log").read_text().splitlines()
        if line.startswith("package publish")
    ]
    assert len(calls) == 2, calls
    for plugin in ("abstract", "sanctum"):
        assert any(
            f"--source-path plugins/{plugin} " in f"{c} "
            and f"--name night-market-{plugin} " in f"{c} "
            and "--family bundle-plugin" in c
            and "--version 1.10.0" in c
            and "athola/claude-night-market@v1.10.0" in c
            for c in calls
        ), calls


def test_a_package_version_already_published_is_a_skip_not_a_failure(
    tmp_path: Path,
) -> None:
    repo = _sandbox(tmp_path)
    _skills(repo, 1)
    shims = _recording_clawhub(
        tmp_path, 'echo "Error: version 1.10.0 already exists" >&2; exit 1'
    )
    result = _run(repo, "clawhub-submit.sh", shims)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Status:  complete" in result.stdout


def test_dry_run_names_every_plugin_package(tmp_path: Path) -> None:
    repo = _sandbox(tmp_path)
    _add_plugin(repo, "sanctum")
    _skills(repo, 1)
    result = _run(repo, "clawhub-submit.sh", _shims(tmp_path), "--dry-run")
    assert result.returncode == 0, result.stdout + result.stderr
    out = result.stdout + result.stderr
    assert "night-market-abstract" in out
    assert "night-market-sanctum" in out


def test_retrying_failures_reaches_past_the_ones_that_keep_failing(
    tmp_path: Path,
) -> None:
    """--retry-failed always took the head of the failed list.

    A slug that failed again kept its place, so two permanently broken
    skills at the front meant every later failure was never retried.
    """
    repo = _sandbox(tmp_path)
    _skills(repo, 3)
    failing = _shims(tmp_path, npx="exit 1")
    _run(repo, "clawhub-batch-publish.sh", failing, "--batch-size", "3")

    partial = tmp_path / "partial"
    partial.mkdir()
    (partial / "npx").write_text(
        '#!/bin/sh\ncase "$*" in *skill-2*) exit 0 ;; esac\nexit 1\n'
    )
    (partial / "npx").chmod(0o755)
    for _ in range(2):
        _run(
            repo,
            "clawhub-batch-publish.sh",
            partial,
            "--retry-failed",
            "--batch-size",
            "2",
        )

    progress = json.loads((repo / ".egregore" / "clawhub-progress.json").read_text())
    assert progress["published"] == ["skill-2"]
    assert sorted(progress["failed"]) == ["skill-0", "skill-1"]


def test_cron_logs_under_the_repo_by_default(tmp_path: Path) -> None:
    """The default log sat in /tmp, where another user could create it.

    Every write to it is fatal under set -e, so a file someone else owned
    stopped each hourly run before the sync started: the attack the lock
    was moved into the repo to prevent.
    """
    repo = _sandbox(tmp_path)
    (repo / "scripts" / "clawhub-submit.sh").write_text("exit 1\n")
    shims = _shims(tmp_path, crontab="exit 0")
    env = {k: v for k, v in os.environ.items() if k != "CLAWHUB_SYNC_LOG"}
    result = subprocess.run(
        ["/bin/bash", str(repo / "scripts" / "clawhub-cron.sh")],
        cwd=repo,
        env={**env, "PATH": f"{shims}:{env['PATH']}", "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "clawhub-cron run" in (repo / ".clawhub-sync.log").read_text()
