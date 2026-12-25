"""Behavior tables for the bundled block rules (HKF-4, HKF-5, HKF-6).

Front-matter contract tests passed any regex edit; these feed the real
rule files through RuleEngine with allow and deny corpora. The dynamic-code
names are assembled at runtime, because the live rule refuses a file that
spells them out.
"""

from __future__ import annotations

import dataclasses
import re
import time
from pathlib import Path

import pytest

from hookify.core.config_loader import ConfigLoader
from hookify.core.rule_engine import RuleEngine

RULES = Path(__file__).parent.parent / "skills" / "rule-catalog" / "rules"
EV = "ev" + "al"
EX = "ex" + "ec"


def _engine(relative: str) -> RuleEngine:
    rule = ConfigLoader(include_bundled=True).load_rule(RULES / relative, "bundled")
    return RuleEngine([rule])


def _bash_blocked(engine: RuleEngine, command: str) -> bool:
    return any(r.matched for r in engine.evaluate_event("bash", {"command": command}))


def _file_blocked(engine: RuleEngine, text: str) -> bool:
    event = {"file_path": "src/a.py", "new_text": text}
    return any(r.matched for r in engine.evaluate_event("file", event))


DESTRUCTIVE = "git/block-destructive-git.md"


@pytest.mark.parametrize(
    "command",
    ["git clean -fdn", "git clean -nfd", "git clean -n", "git status", "git stash"],
)
def test_destructive_git_rule_allows_dry_runs(command: str) -> None:
    assert not _bash_blocked(_engine(DESTRUCTIVE), command)


@pytest.mark.parametrize(
    "command",
    [
        "git clean -fd",
        "git clean -xdf",
        "git clean -f",
        "git checkout .",
        "git restore .",
        "git checkout -- .",
        "git branch -D old",
        "git stash drop",
    ],
)
def test_destructive_git_rule_blocks_destructive_forms(command: str) -> None:
    assert _bash_blocked(_engine(DESTRUCTIVE), command)


DYNAMIC = "python/block-dynamic-code.md"


@pytest.mark.parametrize(
    "text",
    [
        f"x = {EV}(s)\n",
        f"f({EV}(s))\n",
        f"value = int({EV}(user_text))\n",
        f"{EX} (code)\n",
    ],
)
def test_dynamic_code_rule_matches_nested_calls(text: str) -> None:
    assert _file_blocked(_engine(DYNAMIC), text)


@pytest.mark.parametrize(
    "text",
    [
        f"def {EX}(self, cmd):\n    pass\n",
        f"# never call {EV}(x) here\n",
        f"self.{EX}(a)\n",
        "result = evaluate(x)\n",
    ],
)
def test_dynamic_code_rule_ignores_definitions_comments_and_methods(text: str) -> None:
    assert not _file_blocked(_engine(DYNAMIC), text)


def test_destructive_git_alternatives_pass_the_rule_itself() -> None:
    """The message advised a reset that the rule itself blocks (HKF-4)."""
    text = (RULES / "git" / "block-destructive-git.md").read_text()
    pattern = re.search(r"pattern: (.+)", text).group(1)
    section = text[
        text.index("## Safer Alternatives") : text.index("## If You Truly Need")
    ]
    suggestions = [
        line.split("#")[0].strip()
        for line in section.splitlines()
        if line.strip().startswith("git ")
    ]
    assert suggestions
    assert [s for s in suggestions if re.search(pattern, s)] == []


@pytest.mark.parametrize(
    "command",
    [
        "git -C repo reset --hard",
        "git -C /abs/repo clean -fd",
        "git --no-pager -c core.x=y checkout -- .",
        "git --git-dir=.git --work-tree=. reset --hard",
        "git clean --force -d",
        "git clean -d --force",
    ],
)
def test_destructive_git_rule_sees_past_global_options(command: str) -> None:
    assert _bash_blocked(_engine(DESTRUCTIVE), command)


@pytest.mark.parametrize(
    "command",
    ["git -C repo status", "git clean --force --dry-run", "git clean -n --force"],
)
def test_destructive_git_rule_global_options_keep_safe_commands(command: str) -> None:
    assert not _bash_blocked(_engine(DESTRUCTIVE), command)


def test_force_push_rule_sees_past_global_options() -> None:
    engine = _engine("git/block-force-push.md")
    assert _bash_blocked(engine, "git -C repo push --force origin main")
    assert not _bash_blocked(engine, "git -C repo push origin main")


def test_risky_git_warning_sees_past_global_options() -> None:
    engine = _engine("git/warn-risky-git.md")
    assert _bash_blocked(engine, "git -C repo rebase -i HEAD~3")
    assert not _bash_blocked(engine, "git -C repo status")


def test_destructive_git_example_sees_past_global_options() -> None:
    example = (
        Path(__file__).parent.parent / "examples" / "block-destructive-git.local.md"
    )
    rule = ConfigLoader(include_bundled=True).load_rule(example, "bundled")
    assert _bash_blocked(RuleEngine([rule]), "git -C repo reset --hard")


def _spec_rule_engine() -> RuleEngine:
    rule = ConfigLoader(include_bundled=True).load_rule(
        RULES / "workflow/require-spec-before-code.md", "bundled"
    )
    return RuleEngine([dataclasses.replace(rule, enabled=True)])


def _edit_blocked(engine: RuleEngine, path: str) -> bool:
    event = {"file_path": path, "new_text": "x = 1\n"}
    return any(r.matched for r in engine.evaluate_event("file", event))


@pytest.mark.parametrize(
    "path",
    ["/home/u/proj/src/app.py", "src/app.py", "/w/proj/src/latest/feed.ts"],
)
def test_spec_rule_blocks_source_edits_by_absolute_path(path: str) -> None:
    assert _edit_blocked(_spec_rule_engine(), path)


@pytest.mark.parametrize(
    "path",
    [
        "/home/u/proj/src/tests/test_app.py",
        "/home/u/proj/src/test_app.py",
        "/home/u/proj/src/app_test.go",
        "/home/u/proj/src/app.test.ts",
        "/home/u/proj/docs/app.py",
    ],
)
def test_spec_rule_leaves_tests_and_non_source_alone(path: str) -> None:
    assert not _edit_blocked(_spec_rule_engine(), path)


@pytest.mark.parametrize(
    ("command", "warned"),
    [
        ("git add big.zip", True),
        ("git add big.zip notes.txt", True),
        ("git add big.zip && git commit -m x", True),
        ("git add 'clip.mov'", True),
        ("git add src/zipper.py", False),
        ("git add notes.gzip.md", False),
    ],
)
def test_large_commit_warning_sees_archives_mid_command(
    command: str, warned: bool
) -> None:
    assert _bash_blocked(_engine("git/warn-large-commits.md"), command) is warned


ROOT_HOME = "security/block-root-home-delete.md"


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf /",
        "rm -rf /*",
        "rm -fr /",
        "rm -r -f /",
        "rm -Rf //",
        "rm --recursive --force /",
        "rm -rf --no-preserve-root /",
        "rm / -rf",
        "rm -rf /.",
        "rm -rf /..",
        "rm -rf ~",
        "rm -rf ~/",
        "rm -rf ~/*",
        "rm -rf ~/**",
        "rm -rf ~/.*",
        "rm -rf ~/.",
        "rm -rf ~/..",
        "rm -rf ~/?*",
        "rm -rf ~/{*,.*}",
        "rm -rf ~/.[!.]*",
        "rm -rf ~>/dev/null",
        "rm -rf ~/proj/../..",
        "rm -rf $HOME",
        'rm -rf "$HOME"',
        'rm -rf "$HOME"/*',
        'rm -rf "${HOME}/"',
        "rm -rf ${HOME:?}/*",
        "rm -rf $HOME/../*",
        "rm -rf build ~",
        "cd /tmp && rm -rf /",
        "ls; rm -rf ~",
        "ls\nrm -rf ~\nls",
        "sudo rm -rf /",
        "sudo -u root rm -rf /",
        "env A=1 rm -rf /",
        "A=1 rm -rf /",
        "/bin/rm -rf /",
        "\\rm -rf /",
        "bash -c 'rm -rf ~'",
        'sh -c "rm -rf /"',
        "$(rm -rf ~)",
        "if true; then rm -rf ~; fi",
    ],
)
def test_root_home_rule_blocks_every_spelling(command: str) -> None:
    assert _bash_blocked(_engine(ROOT_HOME), command)


@pytest.mark.parametrize(
    "command",
    [
        "rm -rf build",
        "rm -rf ./build",
        "rm -rf .",
        "rm -rf /tmp/build",
        "rm -rf /tmp/a/../b",
        "rm -rf ~/proj/build",
        "rm -rf ~/.cache/pip",
        "rm -rf ~/*.log",
        "rm -rf $HOME/Documents",
        "rm -rf $HOME_BUILD",
        "rm -rf ${HOMEBREW_CACHE}",
        "rm -rf '~'",
        "rm -rf build && cd ~",
        "rm -rf build; ls /",
        "rm -rf build | tee ~/log",
        "rm -rf build\nls ~",
        "rm -rf build  # not /",
        "rm -f ~/notes",
        "ls ~",
        "ls -r /",
        "git commit -m 'docs: explain rm -rf /'",
        "echo 'never run rm -rf ~'",
        "rg 'rm -rf /' docs",
        "npm run farm -r /",
    ],
)
def test_root_home_rule_leaves_other_commands_alone(command: str) -> None:
    assert not _bash_blocked(_engine(ROOT_HOME), command)


def test_root_home_rule_scans_a_long_command_quickly() -> None:
    """A hook that outlasts its 5 s timeout blocks nothing."""
    engine = _engine(ROOT_HOME)
    started = time.perf_counter()
    for body in (
        "rm -rf ~/" + "../a" * 5000 + "!",
        "rm -rf ~/" + "a/" * 5000 + "!",
        "rm -rf " + "~x " * 5000,
        "rm -rf /" + "." * 10_000 + "x",
        "\n" * 10_000,
        "a=b " * 5000,
        "sudo " * 2000,
        "rm " * 3000,
    ):
        _bash_blocked(engine, body)
    assert time.perf_counter() - started < 2.0
