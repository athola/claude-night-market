"""bin/status.sh finds the conjure scripts from any working directory.

It imported usage_logger from the current directory
and ran a quota tracker from ~/.claude/hooks/gemini, a path nothing
installs. Outside plugins/conjure/scripts every section said
"unavailable".
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

STATUS = Path(__file__).resolve().parents[1] / "bin" / "status.sh"


def test_status_reports_from_an_unrelated_directory(tmp_path: Path) -> None:
    """Every section reports, with gemini shimmed to "not authenticated"."""
    shims = tmp_path / "shims"
    shims.mkdir()
    gemini = shims / "gemini"
    gemini.write_text("#!/bin/sh\nexit 1\n")
    gemini.chmod(0o755)
    result = subprocess.run(
        ["/bin/bash", str(STATUS)],
        cwd=tmp_path,
        env={
            **os.environ,
            "HOME": str(tmp_path),
            "PATH": f"{shims}:{os.environ['PATH']}",
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "unavailable" not in result.stdout, result.stdout


def _status_with_recording_gemini(tmp_path: Path, **env: str) -> tuple[str, str]:
    shims = tmp_path / "shims"
    shims.mkdir()
    calls = tmp_path / "gemini-calls"
    gemini = shims / "gemini"
    gemini.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >>"{calls}"\nexit 0\n')
    gemini.chmod(0o755)
    base = {k: v for k, v in os.environ.items() if k != "GEMINI_API_KEY"}
    result = subprocess.run(
        ["/bin/bash", str(STATUS)],
        cwd=tmp_path,
        env={
            **base,
            "HOME": str(tmp_path),
            "PATH": f"{shims}:{os.environ['PATH']}",
            **env,
        },
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout, calls.read_text() if calls.exists() else ""


def test_the_auth_check_never_runs_gemini(tmp_path: Path) -> None:
    """`gemini auth status` decided "Authenticated" from its exit code.

    That command has exited 0 over an unusable credential and 1 over a
    working one, and the gemini-delegation skill forbids judging auth from
    it. Credentials are checked without running the CLI.
    """
    stdout, calls = _status_with_recording_gemini(tmp_path)
    assert calls == ""
    assert "No gemini credentials found" in stdout


def test_an_api_key_or_oauth_file_counts_as_credentials(tmp_path: Path) -> None:
    """Either credential source is reported, without claiming it works."""
    stdout, _ = _status_with_recording_gemini(tmp_path, GEMINI_API_KEY="k")
    assert "GEMINI_API_KEY is set" in stdout

    other = tmp_path / "oauth"
    other.mkdir()
    (other / ".gemini").mkdir()
    (other / ".gemini" / "oauth_creds.json").write_text("{}")
    stdout, _ = _status_with_recording_gemini(other)
    assert "~/.gemini/oauth_creds.json exists" in stdout
