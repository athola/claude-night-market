"""The prompt hook may launch only a few programs per prompt.

Starting a program costs about 0.25 s on a Mac whose security software
checks each launch, and more while a session starts. The hook launched
33 programs to measure a branch and 15 to replay its cache, so it
took 8-12 s on a quiet machine and was killed at its 30 s cap on a busy
one. A killed hook's output is discarded.

These tests count launches because the count is the same on every
machine and a wall-clock limit is not. ``/bin/bash`` is used on purpose:
on macOS it is bash 3.2, which has to launch ``date`` to read the clock.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from _git_repo import commit_lines, forked_repo, git_env

HOOK = Path(__file__).resolve().parents[3] / "hooks" / "user-prompt-submit.sh"

# git to find the repository root, date to age the cache.
CACHED_BUDGET = 2
# One `cat` for the part of a prompt past the first 64 KB.
LARGE_PROMPT_LAUNCHES = 1
# Six git calls, awk, date, mkdir, and one mv for each of three files.
MEASURED_BUDGET = 12


def _shim_every_program(root: Path) -> tuple[Path, Path]:
    """A PATH directory that logs each launch, then runs the real program.

    Every program in the system directories is covered, so one the hook
    starts using later is counted without editing a list here.
    """
    shims = root / "shims"
    shims.mkdir()
    log = root / "launches.log"
    wrapper = root / "wrapper.sh"
    wrapper.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "${{0##*/}}" >> "{log}"\n'
        f'PATH="{os.environ["PATH"]}"\n'
        'exec "${0##*/}" "$@"\n'
    )
    wrapper.chmod(0o755)
    names = {p.name for d in ("/bin", "/usr/bin", "/sbin") for p in Path(d).iterdir()}
    names |= {tool for tool in ("git", "jq") if shutil.which(tool)}
    for name in names:
        (shims / name).symlink_to(wrapper)
    return shims, log


@pytest.fixture
def launches(tmp_path: Path):
    """Run the hook in a red-zone repository and return (context, launches).

    Each run leaves its cache dated 30 s back. WSL's clock steps back a few
    seconds at a time, and the hook does not reuse a cache from the future.
    """
    repo = forked_repo(tmp_path)
    commit_lines(repo, "feature.txt", 2500)
    shims, log = _shim_every_program(tmp_path)

    def run(session: str, prompt: str = "add a feature") -> tuple[str, list[str]]:
        log.write_text("")
        completed = subprocess.run(
            ["/bin/bash", str(HOOK)],
            input=json.dumps({"prompt": prompt, "session_id": session}),
            cwd=repo,
            env=git_env(
                tmp_path,
                XDG_CACHE_HOME=str(tmp_path / "cache"),
                SCOPE_GUARD_CACHE_TTL="600",
                CLAUDE_PLUGIN_ROOT=str(HOOK.parents[1]),
                PATH=str(shims),
            ),
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert completed.returncode == 0, completed.stderr
        (cache,) = (tmp_path / "cache" / "imbue").glob("scope-guard-cache-*.txt")
        measured_at, rest = cache.read_text().split("\n", 1)
        cache.write_text(f"{int(measured_at) - 30}\n{rest}")
        output = json.loads(completed.stdout)["hookSpecificOutput"]
        return output["additionalContext"], log.read_text().split()

    return run


@pytest.mark.unit
def test_launches_stay_within_budget(launches) -> None:
    """Scenario: a first prompt measures, a second replays the cache
    Given a red-zone branch and an empty cache
    When the hook runs twice for one session
    Then each run stays within its launch budget.
    """
    context, measured = launches("s1")
    assert "RED ZONE" in context
    assert len(measured) <= MEASURED_BUDGET, measured

    context, cached = launches("s1")
    assert context == ""
    assert len(cached) <= CACHED_BUDGET, cached


@pytest.mark.unit
def test_a_large_paste_is_read_whole_for_one_launch(launches) -> None:
    """Scenario: a prompt too long for `read`, which takes a byte at a time
    Given a 200 KB prompt with the session id after it
    When the hook runs twice for that session
    Then one extra program reads the rest, and the session is recognized.
    """
    paste = "x" * 200_000
    context, measured = launches("s1", paste)
    assert "RED ZONE" in context
    assert measured.count("cat") == LARGE_PROMPT_LAUNCHES
    assert len(measured) <= MEASURED_BUDGET + LARGE_PROMPT_LAUNCHES, measured

    context, cached = launches("s1", paste)
    assert context == ""
    assert len(cached) <= CACHED_BUDGET + LARGE_PROMPT_LAUNCHES, cached
