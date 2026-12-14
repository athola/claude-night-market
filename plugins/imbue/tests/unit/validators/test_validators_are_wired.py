"""The Nen Court validators are run by something, as documented.

The three validators were documented with repo-relative paths that do not
exist in the plugin cache, and the Iron Law one needed hand-built commit
JSON, so nothing ran any of them. These tests pin the two fixes: `/justify`
pipes the branch's git log into the Iron Law audit, and every command in
the vow-enforcement invocation block runs as written.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest
from _git_repo import commit_lines, git

PLUGIN_ROOT = Path(__file__).resolve().parents[3]
VOW_SKILL = PLUGIN_ROOT / "skills" / "vow-enforcement" / "SKILL.md"
JUSTIFY = PLUGIN_ROOT / "skills" / "justify-playbook" / "SKILL.md"


def _invocation_commands() -> list[str]:
    """Return each example in the block: the lines under one comment."""
    text = VOW_SKILL.read_text(encoding="utf-8")
    section = text.split("### Validator Invocation", 1)[1]
    block = re.search(r"```bash\n(.*?)```", section, re.DOTALL)
    assert block, "no bash block under Validator Invocation"
    examples: list[str] = []
    for line in block.group(1).splitlines():
        if line.strip().startswith("#"):
            examples.append("")
        elif line.strip() and examples:
            examples[-1] += line + "\n"
    return [e for e in examples if e]


@pytest.mark.unit
def test_justify_runs_the_iron_law_audit() -> None:
    text = JUSTIFY.read_text(encoding="utf-8")
    assert '${CLAUDE_PLUGIN_ROOT}/validators/iron_law.py" --git-log' in text
    assert "--format='%x1e%H %ct' --name-only" in text


@pytest.mark.unit
@pytest.mark.parametrize("default_branch", ["main", "master"])
def test_every_documented_invocation_runs(tmp_path: Path, default_branch: str) -> None:
    """Each example exits with a verdict, and the Iron Law one finds the
    impl-first commit whichever default branch the repository uses.
    """
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", default_branch)
    commit_lines(repo, "README.md", 3)
    git(repo, "checkout", "-q", "-b", "feature")
    (repo / "src").mkdir()
    commit_lines(repo, "src/x.py", 1)
    (repo / "tests").mkdir()
    commit_lines(repo, "tests/test_x.py", 1)
    commands = _invocation_commands()
    assert len(commands) == 3
    env = {**os.environ, "CLAUDE_PLUGIN_ROOT": str(PLUGIN_ROOT)}
    for command in commands:
        result = subprocess.run(
            ["bash", "-c", command],
            cwd=repo,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode in (0, 1, 2), (command, result.stderr)
        assert '"verdict"' in result.stdout, (command, result.stderr)
        if "iron_law.py" in command:
            assert result.returncode == 1, result.stdout
