"""The git pre-commit re-check catches index changes the PreToolUse gate cannot see.

The PreToolUse gate reads the index before the Bash command runs, so
``git add -A && git commit``, ``commit -a`` and ``commit <pathspec>`` are
gated against the old index (#1172 NB1). git's own pre-commit hook runs
against the index being committed, and compares it with the one the gate
let through.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import patch

import git_index_recheck
import precommit_gate
import pytest

from tests.conftest import fake_git

_HOOK = Path(git_index_recheck.__file__)
_AGENT_ENV = {"CLAUDECODE": "1"}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """Build a git repo with one commit and a .gauntlet dir in gate mode."""
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "dev@example.com")
    _git(tmp_path, "config", "user.name", "Dev")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-q", "-m", "init")
    gauntlet_dir = tmp_path / ".gauntlet"
    (gauntlet_dir / "state").mkdir(parents=True)
    (gauntlet_dir / "config.json").write_text(json.dumps({"precommit": {}}))
    return tmp_path


def _stage_hash(repo: Path) -> str:
    return precommit_gate.hash_stage_listing(_git(repo, "ls-files", "--stage"))


def _record_now(repo: Path) -> None:
    precommit_gate.record_gated_index(repo / ".gauntlet", _stage_hash(repo))


def _record_path(repo: Path) -> Path:
    return repo / ".gauntlet" / "state" / "gated_index.json"


@pytest.mark.unit
class TestRecheck:
    """recheck() refuses only an agent commit of an index the gate never saw."""

    def test_refuses_when_index_changed_after_the_gate_checked_it(
        self, repo: Path
    ) -> None:
        _record_now(repo)
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")

        refusal = git_index_recheck.recheck(repo, _AGENT_ENV)

        assert refusal is not None
        assert "separate" in refusal

    def test_passes_when_index_matches_the_gated_record(self, repo: Path) -> None:
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")
        _record_now(repo)

        assert git_index_recheck.recheck(repo, _AGENT_ENV) is None

    def test_record_is_consumed_by_the_check(self, repo: Path) -> None:
        _record_now(repo)

        git_index_recheck.recheck(repo, _AGENT_ENV)

        assert not _record_path(repo).exists()

    def test_stale_record_refuses_once_and_says_a_retry_passes(
        self, repo: Path
    ) -> None:
        # A commit with nothing staged never reaches pre-commit, so its
        # record outlives it. The next commit the gate did not see is
        # refused against that old index, and only the message can tell
        # the agent this was not a git add in the same command.
        _record_now(repo)
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")

        refusal = git_index_recheck.recheck(repo, _AGENT_ENV)

        assert refusal is not None
        assert "retry" in refusal
        assert git_index_recheck.recheck(repo, _AGENT_ENV) is None

    def test_passes_when_no_gate_record_exists(self, repo: Path) -> None:
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")

        assert git_index_recheck.recheck(repo, _AGENT_ENV) is None

    def test_unreadable_record_refuses(self, repo: Path) -> None:
        _record_path(repo).write_text("{not json")

        assert git_index_recheck.recheck(repo, _AGENT_ENV) is not None

    def test_human_commit_outside_claude_code_is_not_checked(self, repo: Path) -> None:
        _record_now(repo)
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")

        assert git_index_recheck.recheck(repo, {}) is None

    def test_mode_off_by_env_is_not_checked(self, repo: Path) -> None:
        _record_now(repo)
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")
        env = {**_AGENT_ENV, "GAUNTLET_PRECOMMIT_MODE": "off"}

        assert git_index_recheck.recheck(repo, env) is None

    @pytest.mark.parametrize("mode", ["nudge", "off"])
    def test_non_gate_config_mode_is_not_checked(self, repo: Path, mode: str) -> None:
        (repo / ".gauntlet" / "config.json").write_text(
            json.dumps({"precommit": {"mode": mode}})
        )
        _record_now(repo)
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")

        assert git_index_recheck.recheck(repo, _AGENT_ENV) is None

    def test_repo_without_gauntlet_dir_is_not_checked(self, tmp_path: Path) -> None:
        _git(tmp_path, "init", "-q")

        assert git_index_recheck.recheck(tmp_path, _AGENT_ENV) is None


@pytest.mark.unit
class TestGateRecordsWhatItLetThrough:
    """main() writes the record on each path that lets a gate-mode commit run."""

    def _hook_input(self) -> dict[str, object]:
        return {"tool_input": {"command": "git add -A && git commit -m x"}}

    def test_records_the_index_on_a_token_pass(self, tmp_gauntlet_dir: Path) -> None:
        with (
            patch.object(
                precommit_gate, "_get_gauntlet_dir", return_value=tmp_gauntlet_dir
            ),
            patch("precommit_gate.subprocess.run", side_effect=fake_git(["a.py"])),
        ):
            staged_hash = precommit_gate._get_staged_hash()
            precommit_gate.write_pass_token(tmp_gauntlet_dir, staged_hash)
            assert precommit_gate.main(self._hook_input()) is None

        record = json.loads(
            (tmp_gauntlet_dir / "state" / "gated_index.json").read_text()
        )
        assert record["staged_hash"] == staged_hash

    def test_records_the_clean_index_when_nothing_is_staged(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        with (
            patch.object(
                precommit_gate, "_get_gauntlet_dir", return_value=tmp_gauntlet_dir
            ),
            patch("precommit_gate.subprocess.run", side_effect=fake_git([])),
        ):
            assert precommit_gate.main(self._hook_input()) is None

        assert (tmp_gauntlet_dir / "state" / "gated_index.json").exists()

    def test_nudge_mode_writes_no_record(self, tmp_gauntlet_dir: Path) -> None:
        (tmp_gauntlet_dir / "config.json").write_text(
            json.dumps({"precommit": {"mode": "nudge"}})
        )
        with (
            patch.object(
                precommit_gate, "_get_gauntlet_dir", return_value=tmp_gauntlet_dir
            ),
            patch("precommit_gate.subprocess.run", side_effect=fake_git([])),
        ):
            precommit_gate.main(self._hook_input())

        assert not (tmp_gauntlet_dir / "state" / "gated_index.json").exists()


@pytest.mark.unit
class TestInstall:
    """install() wires the re-check into git without clobbering a hook."""

    def test_writes_an_executable_pre_commit_hook(self, repo: Path) -> None:
        assert git_index_recheck.install(repo) == 0

        hook = repo / ".git" / "hooks" / "pre-commit"
        assert os.access(hook, os.X_OK)
        assert str(_HOOK) in hook.read_text()

    def test_installed_hook_refuses_add_and_commit_in_one_command(
        self, repo: Path
    ) -> None:
        git_index_recheck.install(repo)
        _record_now(repo)
        (repo / "b.py").write_text("y = 2\n")

        commit = subprocess.run(
            ["sh", "-c", "git add -A && git commit -q -m sneak"],
            cwd=repo,
            env={**os.environ, **_AGENT_ENV},
            capture_output=True,
            text=True,
        )

        assert commit.returncode != 0
        assert "gauntlet" in commit.stderr
        assert _git(repo, "log", "--oneline").count("\n") == 1

    def test_leaves_an_existing_hook_alone(self, repo: Path) -> None:
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nmake lint\n")

        assert git_index_recheck.install(repo) == 1
        assert hook.read_text() == "#!/bin/sh\nmake lint\n"

    @pytest.mark.parametrize(
        "old_line",
        [
            'python3 "/cache/gauntlet/1.10.4/scripts/git_index_recheck.py" || exit 1',
            git_index_recheck._hook_line(Path("/cache/1.10.4/git_index_recheck.py")),
            "python3 /cache/gauntlet/1.10.4/scripts/git_index_recheck.py || exit 1",
            '/usr/bin/python3 "/cache/1.10.4/git_index_recheck.py" || exit 1',
            git_index_recheck._hook_line(Path("/Users/a b/cache/git_index_recheck.py")),
        ],
        ids=[
            "pre-guard-format",
            "older-plugin-version",
            "unquoted",
            "full-python",
            "path-with-space",
        ],
    )
    def test_reinstall_replaces_an_older_gauntlet_line(
        self, repo: Path, old_line: str
    ) -> None:
        """GIVEN a hook holding a line an older gauntlet wrote
        WHEN install runs again
        THEN that line becomes the current one and the user's lines stay,
        so a deleted plugin-cache version cannot keep aborting every commit
        """
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text(f"#!/bin/sh\nmake lint\n{old_line}\n")

        assert git_index_recheck.install(repo) == 0
        assert hook.read_text() == (
            f"#!/bin/sh\nmake lint\n{git_index_recheck._HOOK_LINE}\n"
        )

    def test_reinstall_keeps_user_lines_that_only_name_the_script(
        self, repo: Path
    ) -> None:
        """A comment or a user command that mentions the file is not ours."""
        hook = repo / ".git" / "hooks" / "pre-commit"
        user = (
            "#!/bin/sh\n# needs git_index_recheck.py\n"
            "make lint # see git_index_recheck.py\nmake test\n"
            'python3 "/x/git_index_recheck.py" && make lint\n'
            'if [ -f "/x/git_index_recheck.py" ]; then python3 "/x/git_index_recheck.py"'
            " || exit 1; else echo hi; make lint; fi\n"
        )
        hook.write_text(user)

        assert git_index_recheck.install(repo) == 1
        assert hook.read_text() == user

    def test_refused_install_prints_the_line_to_add(
        self, repo: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a hook with no line gauntlet wrote
        WHEN install runs
        THEN stderr carries the exact line to add, since the user must
        paste it by hand
        """
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nmake lint\n")

        git_index_recheck.install(repo)

        assert git_index_recheck._HOOK_LINE in capsys.readouterr().err.splitlines()

    def test_reinstall_collapses_several_older_lines_into_one(self, repo: Path) -> None:
        """GIVEN a hook holding two lines older gauntlets wrote
        WHEN install runs again
        THEN one current line replaces the first and the second is dropped,
        so the recheck does not run twice per commit
        """
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text(
            "#!/bin/sh\n"
            'python3 "/cache/1.10.3/git_index_recheck.py" || exit 1\n'
            "make lint\n"
            'python3 "/cache/1.10.4/git_index_recheck.py" || exit 1\n'
        )

        assert git_index_recheck.install(repo) == 0
        assert hook.read_text() == (
            f"#!/bin/sh\n{git_index_recheck._HOOK_LINE}\nmake lint\n"
        )

    def test_second_install_is_a_no_op(self, repo: Path) -> None:
        git_index_recheck.install(repo)
        first = (repo / ".git" / "hooks" / "pre-commit").read_text()

        assert git_index_recheck.install(repo) == 0
        assert (repo / ".git" / "hooks" / "pre-commit").read_text() == first


@pytest.mark.unit
class TestInstalledHookOutlivesItsScript:
    """A plugin update removes the versioned script the hook names."""

    def test_commit_proceeds_with_a_warning_when_the_script_is_gone(
        self, repo: Path, tmp_path_factory: pytest.TempPathFactory
    ) -> None:
        gone = tmp_path_factory.mktemp("old-version") / "git_index_recheck.py"
        with patch.object(
            git_index_recheck,
            "_HOOK_LINE",
            git_index_recheck._hook_line(gone),
        ):
            git_index_recheck.install(repo)
        (repo / "b.py").write_text("y = 2\n")
        _git(repo, "add", "b.py")

        commit = subprocess.run(
            ["git", "commit", "-q", "-m", "after update"],
            cwd=repo,
            env={**os.environ, **_AGENT_ENV},
            capture_output=True,
            text=True,
        )

        assert commit.returncode == 0, commit.stderr
        assert "--install" in commit.stderr
        assert str(gone) in commit.stderr


@pytest.mark.unit
class TestGateDeniesWhenTheIndexCannotBeRead:
    """An unreadable index is never recorded as the gated one."""

    def test_empty_hash_denies_and_records_nothing(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        with (
            patch.object(
                precommit_gate, "_get_gauntlet_dir", return_value=tmp_gauntlet_dir
            ),
            patch.object(precommit_gate, "_get_staged_hash", return_value=""),
        ):
            precommit_gate.write_pass_token(tmp_gauntlet_dir, "")
            decision = precommit_gate.main(
                {"tool_input": {"command": "git commit -m x"}}
            )

        assert decision is not None
        output = decision["hookSpecificOutput"]
        assert output["permissionDecision"] == "deny"
        assert "unable to read" in output["permissionDecisionReason"]
        assert not (tmp_gauntlet_dir / "state" / "gated_index.json").exists()

    def test_staged_files_unreadable_after_the_hash_denies(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        """GIVEN git answered the index hash but not the staged-file list
        WHEN a gate-mode commit has no pass token
        THEN it is denied for an unreadable index, and nothing is recorded
        """
        with (
            patch.object(
                precommit_gate, "_get_gauntlet_dir", return_value=tmp_gauntlet_dir
            ),
            patch.object(precommit_gate, "_get_staged_hash", return_value="abc123"),
            patch.object(precommit_gate, "_get_staged_files", return_value=None),
            patch.object(precommit_gate, "_graph_risk_context", return_value=None),
            patch.object(precommit_gate, "_graph_staleness_warning", return_value=None),
        ):
            decision = precommit_gate.main(
                {"tool_input": {"command": "git commit -m x"}}
            )

        assert decision is not None
        output = decision["hookSpecificOutput"]
        assert output["permissionDecision"] == "deny"
        assert "unable to read" in output["permissionDecisionReason"]
        assert not (tmp_gauntlet_dir / "state" / "gated_index.json").exists()


@pytest.mark.unit
class TestOneCommitPerCommand:
    """The gate records one index, so it can stand behind one commit (R1)."""

    def _decide(self, tmp_gauntlet_dir: Path, command: str):
        with (
            patch.object(
                precommit_gate, "_get_gauntlet_dir", return_value=tmp_gauntlet_dir
            ),
            patch.object(precommit_gate, "_get_staged_hash", return_value="abc123"),
            patch.object(precommit_gate, "_graph_risk_context", return_value=None),
            patch.object(precommit_gate, "_graph_staleness_warning", return_value=None),
        ):
            return precommit_gate.main({"tool_input": {"command": command}})

    def test_a_second_commit_in_one_command_is_denied(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        """GIVEN gate mode
        WHEN one Bash command runs two git commits
        THEN it is denied before either runs, and nothing is recorded
        """
        decision = self._decide(
            tmp_gauntlet_dir, "git commit -m a && git add b && git commit -m b"
        )

        assert decision is not None
        output = decision["hookSpecificOutput"]
        assert output["permissionDecision"] == "deny"
        assert "one git commit" in output["permissionDecisionReason"]
        assert not (tmp_gauntlet_dir / "state" / "gated_index.json").exists()

    @pytest.mark.parametrize(
        "command",
        [
            'bash -c "git commit -m a && git commit -m b"',
            "sh -c 'git commit -m a; git commit -m b'",
            "for i in 1 2; do git commit -m x; done",
            "while true; do\n  git commit -m x\ndone",
            "while true\ndo\n  git commit -m x\ndone",
            'bash -lc "git commit -m a; git commit -m b"',
            'bash -xc "git commit -m a; git commit -m b"',
            'env bash -c "git commit -m a; git commit -m b"',
            'eval "git commit -m a; git commit -m b"',
            'env FOO=1 bash -c "git commit -m a; git commit -m b"',
            'FOO=1 bash -c "git commit -m a; git commit -m b"',
            'env -u X bash -c "git commit -m a; git commit -m b"',
            'sudo bash -c "git commit -m a; git commit -m b"',
            'nohup bash -c "git commit -m a; git commit -m b"',
            '/usr/bin/env bash -c "git commit -m a; git commit -m b"',
            'sudo -p pw bash -c "git commit -m a; git commit -m b"',
            'timeout 5 bash -c "git commit -m a; git commit -m b"',
            'nice -n 5 bash -c "git commit -m a; git commit -m b"',
            'sudo -n bash -c "git commit -m a; git commit -m b"',
            'time -p bash -c "git commit -m a; git commit -m b"',
        ],
    )
    def test_a_commit_that_can_run_twice_is_denied(
        self, tmp_gauntlet_dir: Path, command: str
    ) -> None:
        """GIVEN gate mode
        WHEN a shell script or a loop holds the commit
        THEN it is denied: one split segment can still run git commit twice
        """
        decision = self._decide(tmp_gauntlet_dir, command)

        assert decision is not None
        assert decision["hookSpecificOutput"]["permissionDecision"] == "deny"

    @pytest.mark.parametrize(
        "command",
        [
            'bash -c "git commit -m a"',
            'git commit -m "for each file; do not skip the git commit hook"',
            "echo things to do\ngit commit -m x",
            "git add do\ngit commit -m x",
            'bash -lc "git commit -m a"',
            "env FOO=1 git commit -m x",
        ],
    )
    def test_one_commit_in_a_script_or_a_message_naming_a_loop_passes(
        self, tmp_gauntlet_dir: Path, command: str
    ) -> None:
        decision = self._decide(tmp_gauntlet_dir, command)

        assert decision is None or (
            decision["hookSpecificOutput"].get("permissionDecision") != "deny"
        )

    def test_nudge_mode_lets_two_commits_through(self, tmp_gauntlet_dir: Path) -> None:
        """GIVEN nudge mode, where nothing is recorded or refused
        WHEN one Bash command runs two git commits
        THEN the gate does not deny it for that
        """
        (tmp_gauntlet_dir / "config.json").write_text(
            json.dumps({"precommit": {"mode": "nudge"}})
        )
        decision = self._decide(tmp_gauntlet_dir, "git commit -m a; git commit -m b")

        reason = (
            (decision or {})
            .get("hookSpecificOutput", {})
            .get("permissionDecisionReason", "")
        )
        assert "one git commit" not in reason


@pytest.mark.unit
class TestInstalledHookCatchesTheIndexGitBuilds:
    """commit -a and commit <paths> commit an index git builds in the command."""

    @pytest.mark.parametrize(
        "command", ["git commit -qam sneak", "git commit -qm sneak a.py"]
    )
    def test_the_commit_is_refused(self, repo: Path, command: str) -> None:
        """GIVEN the gate recorded the index and the hook is installed
        WHEN a commit stages tracked a.py itself
        THEN git's hook refuses it and no commit lands
        """
        git_index_recheck.install(repo)
        _record_now(repo)
        (repo / "a.py").write_text("x = 2\n")

        commit = subprocess.run(
            ["sh", "-c", command],
            cwd=repo,
            env={**os.environ, **_AGENT_ENV},
            capture_output=True,
            text=True,
        )

        assert commit.returncode != 0
        assert "gauntlet" in commit.stderr
        assert _git(repo, "log", "--oneline").count("\n") == 1


@pytest.mark.unit
class TestRecheckWhenGitFails:
    """A git failure while listing the index refuses with a message (R18)."""

    def test_refuses_without_a_traceback(self, repo: Path) -> None:
        """GIVEN a gate record
        WHEN git cannot list the index during the recheck
        THEN recheck returns a refusal naming the failure instead of raising
        """
        _record_now(repo)

        with patch.object(git_index_recheck.subprocess, "run", fake_git(None)):
            refusal = git_index_recheck.recheck(repo, _AGENT_ENV)

        assert refusal is not None
        assert "could not list the index" in refusal


@pytest.mark.unit
class TestGatedIndexRecord:
    """The record's writer and reader live together and agree on its shape."""

    def test_an_empty_hash_is_refused_at_the_writer(
        self, tmp_gauntlet_dir: Path
    ) -> None:
        """GIVEN git did not answer, which reads as an empty hash
        WHEN it would be recorded
        THEN recording raises, because the recheck would blame a git add
        """
        with pytest.raises(ValueError, match="empty"):
            precommit_gate.record_gated_index(tmp_gauntlet_dir, "")

    def test_consume_returns_the_hash_once(self, tmp_gauntlet_dir: Path) -> None:
        """GIVEN a recorded index
        WHEN it is consumed twice
        THEN the first read returns the hash and the second finds no record
        """
        precommit_gate.record_gated_index(tmp_gauntlet_dir, "abc123")

        assert precommit_gate.consume_gated_index(tmp_gauntlet_dir) == "abc123"
        assert precommit_gate.consume_gated_index(tmp_gauntlet_dir) is None

    def test_a_corrupt_record_consumes_as_empty(self, tmp_gauntlet_dir: Path) -> None:
        """GIVEN a record that does not parse
        WHEN it is consumed
        THEN it reads as "" (present but unusable) and is removed
        """
        record = tmp_gauntlet_dir / "state" / "gated_index.json"
        record.write_text("{not json")

        assert precommit_gate.consume_gated_index(tmp_gauntlet_dir) == ""
        assert not record.exists()
