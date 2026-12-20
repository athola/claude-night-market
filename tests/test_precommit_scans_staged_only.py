"""Pre-commit hooks that receive staged filenames must not also recurse the repo.

The production bandit hook passed ``-r .``, so one staged .py file set off a
scan of all 599 non-test modules (9-12 s, against 0.3 s for the file alone),
repeated in every pre-commit partition. CI's security workflow and
``make security`` keep the whole-repo scan.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def _hooks() -> list[dict]:
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    return [hook for repo in config["repos"] for hook in repo.get("hooks", [])]


def test_no_filename_hook_recurses_the_whole_tree() -> None:
    offenders = [
        hook.get("name", hook["id"])
        for hook in _hooks()
        if hook.get("pass_filenames", True) and "-r" in hook.get("args", [])
    ]
    assert offenders == []


def test_production_bandit_leaves_tests_to_the_tests_profile() -> None:
    (production,) = [
        h for h in _hooks() if h.get("name") == "bandit (production profile)"
    ]
    assert re.search(production["exclude"], "plugins/foo/tests/test_x.py")
    assert re.search(production["exclude"], "tests/unit/test_y.py")
    assert not re.search(production["exclude"], "plugins/foo/src/foo/core.py")
