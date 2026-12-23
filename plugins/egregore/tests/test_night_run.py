"""Tests for the night-run driver.

The driver is where the invariants stop being pure functions and start
being an order of operations. What is pinned here is that order: the
diff and the test output are captured by the driver, out-of-scope files
are reverted before any judge sees them, and the loop stops rather than
improvising when it runs out of attempts, budget, or evidence.
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import time
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import night_run
import pytest
import worktree_git
from budget import Budget
from handoff_gate import Handoff


class FakeRunner:
    """A scripted command runner. Records every command it was given.

    ``Runner.run`` takes argv, so ``argv`` holds what the driver
    actually built. ``calls`` holds the same commands joined back into
    strings, which is what the substring assertions below read. The
    join happens here, in a test double, and not on the path to
    ``subprocess.run``.
    """

    def __init__(self, script: dict[str, tuple[int, str]]) -> None:
        """Map a command substring to the (exit code, output) it yields."""
        self.script = script
        self.calls: list[str] = []
        self.argv: list[list[str]] = []

    def run(
        self,
        command: Sequence[str],
        cwd: Path | None = None,
        timeout: int = 0,
        env=None,
    ):
        del cwd, timeout
        self.argv.append(list(command))
        joined = shlex.join(command)
        self.calls.append(joined)
        for key, (code, out) in self.script.items():
            if key in joined:
                return night_run.Completed(returncode=code, output=out)
        return night_run.Completed(returncode=0, output="")


def task(expect: str = "pass", match: str = "1 passed") -> dict:
    return {
        "id": "T1",
        "title": "do the thing",
        "change": "change the thing",
        "files": ["a/b.py"],
        "evidence": {"command": "pytest -q", "expect": expect, "match": match},
        "depends_on": [],
    }


HANDOFF = Handoff(
    item="NS-001",
    title="Run one task",
    branch="night/NS-001",
    base_branch="main",
    scope={"allow_paths": ["a/"], "max_diff_lines": 200},
    commands={"setup": "uv sync", "test": "pytest -q", "full_test": "pytest -q"},
    budget={
        "max_tasks": 6,
        "max_attempts_per_task": 3,
        "implementer_timeout_s": 900,
    },
    implementer={"provider": "auto", "allow_on_plan_fallback": False},
    babysitter={"model": "sonnet"},
)


class TestGroundTruthIsCapturedByTheDriver:
    """The driver runs the checks itself."""

    def test_driver_runs_the_evidence_command_itself(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert any("pytest -q" in c for c in runner.calls)

    def test_driver_reads_the_diff_itself(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert any("diff" in c for c in runner.calls)

    def test_a_lying_implementer_cannot_pass_a_red_task(self, tmp_path: Path) -> None:
        """The implementer says done; the test says failed. The test wins."""
        runner = FakeRunner(
            {
                "delegation_executor": (0, "DONE. All tests pass."),
                "pytest -q": (1, "1 failed"),
            }
        )
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert result.verdict == "FAIL"


class TestAnImplementerThatNeverRan:
    """A failed dispatch that changed nothing leaves nothing to judge."""

    @pytest.mark.parametrize("evidence", [(0, "1 passed"), (1, "1 failed")])
    def test_it_is_blocked_with_the_reason_it_printed(
        self, tmp_path: Path, evidence: tuple[int, str]
    ) -> None:
        runner = FakeRunner(
            {
                "delegation_executor": (2, "python3: can't open file: No such file"),
                "pytest -q": evidence,
            }
        )
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert result.verdict == "BLOCKED"
        assert result.attempts == 1
        assert "exited 2" in result.reason
        assert "No such file" in result.reason

    def test_a_failed_implementer_that_wrote_files_is_still_judged(
        self, tmp_path: Path
    ) -> None:
        runner = FakeRunner(
            {
                "delegation_executor": (124, "timed out"),
                "diff HEAD --name-only": (0, "a/b.py\n"),
                "pytest -q": (0, "1 passed"),
            }
        )
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert result.verdict == "PASS"


class TestScopeEnforcement:
    """Out-of-scope edits are reverted before judging."""

    def test_out_of_scope_file_is_reverted_before_judging(self, tmp_path: Path) -> None:
        runner = FakeRunner(
            {
                "diff HEAD --name-only": (0, "a/b.py\nsecrets/keys.txt\n"),
                "pytest -q": (0, "1 passed"),
            }
        )
        judged: list[bool] = []

        def babysitter(**_):
            judged.append(True)
            return ("PASS", "", "")

        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=babysitter
        )
        assert result.verdict in {"FAIL", "BLOCKED"}
        assert any(
            "restore --source=HEAD --staged --worktree --" in c
            and "secrets/keys.txt" in c
            for c in runner.calls
        )
        assert judged == [], "the babysitter must not see out-of-scope work"


class TestAttempts:
    """Retry budget, and when retrying is pointless."""

    def test_retries_up_to_the_budget_then_blocks(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (1, "1 failed")})
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("FAIL", "no", "")
        )
        assert result.verdict in {"FAIL", "BLOCKED"}
        assert result.attempts == 3

    def test_stops_at_the_first_pass(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert result.verdict == "PASS"
        assert result.attempts == 1

    def test_a_blocking_objective_does_not_retry(self, tmp_path: Path) -> None:
        """A test that should fail but passes is not fixable by retrying."""
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        result = night_run.run_task(
            task(expect="fail", match="1 failed"),
            HANDOFF,
            tmp_path,
            runner,
            babysitter=lambda **_: ("PASS", "", ""),
        )
        assert result.verdict == "BLOCKED"
        assert result.attempts == 1


class TestImplementerDispatch:
    """Implementation goes off-plan, with no silent fallback."""

    def test_implementer_is_dispatched_off_plan(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        dispatch = [c for c in runner.calls if "delegation_executor" in c]
        assert dispatch, "implementation must go through conjure's delegation executor"
        assert "auto" in dispatch[0]

    def test_no_claude_fallback_unless_the_item_allows_it(self, tmp_path: Path) -> None:
        runner = FakeRunner(
            {
                "delegation_executor": (1, "providers_exhausted"),
                "pytest -q": (1, "1 failed"),
            }
        )
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("FAIL", "", "")
        )
        assert result.verdict == "BLOCKED"
        assert "providers_exhausted" in result.reason
        assert not any("claude --print" in c for c in runner.calls)


class TestProofLedger:
    """Every attempt leaves a row a human can read."""

    def test_every_attempt_is_recorded(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (1, "1 failed")})
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("FAIL", "no", "")
        )
        assert len(result.ledger) == result.attempts
        for row in result.ledger:
            assert row["command"] == "pytest -q"
            assert "exit" in row

    def test_ledger_rows_carry_the_raw_output(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert result.ledger[0]["output"] == "1 passed"


@pytest.mark.parametrize("provider", ["auto", "minimax", "qwen"])
def test_provider_is_passed_through(tmp_path: Path, provider: str) -> None:
    handoff = replace(HANDOFF, implementer={"provider": provider})
    runner = FakeRunner({"pytest -q": (0, "1 passed")})
    night_run.run_task(
        task(), handoff, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
    )
    assert any(provider in c for c in runner.calls if "delegation_executor" in c)


class TestBudgetReuse:
    """The driver honors egregore's existing cooldown, not a second one.

    Folding the night-shift driver into egregore means it shares the
    cooldown that ``watchdog.sh`` and ``budget.py`` already agree on. A
    parallel cooldown file would be a second source of truth and the two
    would drift.
    """

    def test_cooldown_stops_the_task_before_any_dispatch(self, tmp_path: Path) -> None:

        future = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
        cooling = Budget(cooldown_until=future)
        runner = FakeRunner({"pytest -q": (0, "1 passed")})

        result = night_run.run_task(
            task(),
            HANDOFF,
            tmp_path,
            runner,
            babysitter=lambda **_: ("PASS", "", ""),
            budget=cooling,
        )
        assert result.verdict == "BLOCKED"
        assert "cooldown" in result.reason
        assert runner.calls == [], "nothing may run during a cooldown"

    def test_an_expired_cooldown_does_not_stop_the_task(self, tmp_path: Path) -> None:

        past = (datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat()
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        result = night_run.run_task(
            task(),
            HANDOFF,
            tmp_path,
            runner,
            babysitter=lambda **_: ("PASS", "", ""),
            budget=Budget(cooldown_until=past),
        )
        assert result.verdict == "PASS"

    def test_no_budget_means_no_cooldown_check(self, tmp_path: Path) -> None:
        runner = FakeRunner({"pytest -q": (0, "1 passed")})
        result = night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        assert result.verdict == "PASS"


class TestSubprocessRunner:
    """The real runner. This is the argv path the security review shaped."""

    def test_runs_a_command_and_captures_stdout(self, tmp_path: Path) -> None:
        result = night_run.SubprocessRunner().run(["echo", "hello"], cwd=tmp_path)
        assert result.returncode == 0
        assert "hello" in result.output

    def test_captures_stderr_too(self, tmp_path: Path) -> None:
        """A crash is evidence. A runner that drops stderr is silent on it."""
        script = tmp_path / "boom.py"
        script.write_text("import sys\nsys.stderr.write('boom')\nsys.exit(3)\n")
        result = night_run.SubprocessRunner().run(
            ["python3", str(script)], cwd=tmp_path
        )
        assert result.returncode == 3
        assert "boom" in result.output

    def test_no_shell_means_metacharacters_are_literal(self, tmp_path: Path) -> None:
        """`;` reaches echo as an argument; it does not start a new command."""
        marker = tmp_path / "pwned"
        result = night_run.SubprocessRunner().run(
            ["echo", "a", ";", "touch", str(marker)], cwd=tmp_path
        )
        assert result.returncode == 0
        assert ";" in result.output
        assert not marker.exists(), "a shell would have created this file"

    def test_a_command_line_passed_as_one_word_is_not_re_split(
        self, tmp_path: Path
    ) -> None:
        """The runner takes argv, so it never parses a string into words.

        This is what the protocol change bought. The runner used to
        ``shlex.split`` whatever it was handed, so a caller who built the
        string by hand had its quoting honoured and its words separated.
        Handing the same text as one argv element now looks for a binary
        by that literal name and fails at 127, which is loud, rather than
        running ``touch`` as a second word, which is not.
        """
        marker = tmp_path / "pwned"
        result = night_run.SubprocessRunner().run(
            [f"echo a ; touch {marker}"], cwd=tmp_path
        )
        assert result.returncode == 127
        assert not marker.exists()

    def test_a_missing_binary_is_reported_not_raised(self, tmp_path: Path) -> None:
        result = night_run.SubprocessRunner().run(
            ["definitely-not-a-binary"], cwd=tmp_path
        )
        assert result.returncode == 127
        assert "definitely-not-a-binary" in result.output

    def test_an_empty_command_is_reported(self, tmp_path: Path) -> None:
        """An empty argv still reaches the runner from the text boundary.

        ``_argv_from_text`` returns ``[]`` for a handoff that declares a
        blank command, so this guard defends a real boundary rather than
        an internal invariant.
        """
        assert night_run._argv_from_text("   ") == []
        result = night_run.SubprocessRunner().run([], cwd=tmp_path)
        assert result.returncode == 1
        assert "empty" in result.output

    def test_a_timeout_is_reported_with_the_conventional_code(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The subprocess layer raises the timeout, so nothing waits on a clock."""
        seen: dict[str, object] = {}

        class _SilentHang:
            pid = 4242

            def __init__(self, argv, **_kwargs):
                self.argv = argv
                self.waits = 0

            def communicate(self, timeout=None):
                self.waits += 1
                if self.waits == 1:
                    seen["timeout"] = timeout
                    raise subprocess.TimeoutExpired(cmd=self.argv, timeout=timeout)
                return "", ""

        monkeypatch.setattr(night_run.subprocess, "Popen", _SilentHang)
        monkeypatch.setattr(
            night_run.os, "killpg", lambda pid, sig: seen.update(killed=pid)
        )
        result = night_run.SubprocessRunner().run(
            ["python3", "slow.py"], cwd=tmp_path, timeout=7
        )
        assert seen["timeout"] == 7
        assert seen["killed"] == 4242
        assert result.returncode == night_run.TIMEOUT_EXIT
        assert result.output == "timed out after 7s"

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX process groups")
    def test_a_timeout_keeps_what_the_command_printed_before_it(
        self, tmp_path: Path
    ) -> None:
        """Partial output is the only evidence of where a hung run stopped."""
        script = tmp_path / "hang.py"
        script.write_text(
            "import sys, time\n"
            "print('reached step three', flush=True)\n"
            "time.sleep(30)\n"
        )
        result = night_run.SubprocessRunner().run(
            [sys.executable, str(script)], cwd=tmp_path, timeout=2
        )
        assert result.returncode == night_run.TIMEOUT_EXIT
        assert "reached step three" in result.output
        assert "timed out after 2s" in result.output

    @pytest.mark.skipif(sys.platform == "win32", reason="POSIX process groups")
    def test_a_timeout_kills_the_grandchild_too(self, tmp_path: Path) -> None:
        """``uv run pytest`` is a grandchild; killing only the child orphans it."""
        pidfile = tmp_path / "grandchild.pid"
        script = tmp_path / "spawn.py"
        script.write_text(
            "import subprocess, sys, time\n"
            "child = subprocess.Popen(['sleep', '30'])\n"
            f"open({str(pidfile)!r}, 'w').write(str(child.pid))\n"
            "time.sleep(30)\n"
        )
        result = night_run.SubprocessRunner().run(
            [sys.executable, str(script)], cwd=tmp_path, timeout=2
        )
        assert result.returncode == night_run.TIMEOUT_EXIT
        grandchild = int(pidfile.read_text())
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(grandchild, 0)
            except ProcessLookupError:
                return
            time.sleep(0.05)
        os.kill(grandchild, signal.SIGKILL)
        pytest.fail(f"grandchild {grandchild} outlived the timeout")


class TestTheItemWorktreeStaysInsideTheRepository:
    """What runs in the worktree is `git checkout -- .` and `git clean -fd`.

    A handoff-declared worktree outside the repository would point those
    at someone else's files, so every escape is refused before use.
    """

    def test_no_declared_worktree_uses_the_per_item_default(
        self, tmp_path: Path
    ) -> None:
        assert night_run._item_worktree(tmp_path, "NS-001", None) == (
            tmp_path / ".egregore/worktrees/NS-001"
        )

    @pytest.mark.parametrize(
        "declared", ["/", "/tmp/elsewhere", "../sibling", "a/../../b"]
    )
    def test_an_absolute_or_parent_path_is_refused(
        self, tmp_path: Path, declared: str
    ) -> None:
        with pytest.raises(ValueError, match="relative path inside"):
            night_run._item_worktree(tmp_path, "NS-001", declared)

    def test_an_item_id_cannot_escape_through_the_default(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="relative path inside"):
            night_run._item_worktree(tmp_path, "../../../tmp/evil", None)

    def test_a_non_string_worktree_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="must be a string"):
            night_run._item_worktree(tmp_path, "NS-001", ["wt"])

    def test_a_symlink_that_leaves_the_repository_is_refused(
        self, tmp_path: Path
    ) -> None:
        root = tmp_path / "repo"
        root.mkdir()
        outside = tmp_path / "outside"
        outside.mkdir()
        (root / "wt").symlink_to(outside)
        with pytest.raises(ValueError, match="resolves outside"):
            night_run._item_worktree(root, "NS-001", "wt")

    def test_a_relative_path_inside_the_repository_is_resolved(
        self, tmp_path: Path
    ) -> None:
        assert night_run._item_worktree(tmp_path, "NS-001", "trees/one") == (
            (tmp_path / "trees" / "one").resolve()
        )


def test_git_unquote_decodes_simple_escapes_in_a_quoted_path() -> None:
    """Git writes a tab or newline in a path as a backslash escape.

    GIVEN a path git quoted with tab and newline escapes
    WHEN the name is unquoted
    THEN the escapes become the tab and newline characters.
    """
    assert worktree_git.git_unquote('"col\\tumn\\nrow"') == "col\tumn\nrow"


def test_git_unquote_keeps_the_bytes_of_a_name_that_is_not_utf8() -> None:
    r"""A Latin-1 name must unquote to the file that is on disk.

    GIVEN the name ``caf\351.txt`` as git quotes the byte 0xE9
    WHEN the name is unquoted and handed to the filesystem
    THEN it encodes back to the original bytes, so ``git clean`` and the
    diff reach the real file rather than a replacement character's path
    """
    name = worktree_git.git_unquote('"caf\\351.txt"')

    assert os.fsencode(name) == b"caf\xe9.txt"


def test_a_proof_names_a_reverted_file_that_is_not_utf8(tmp_path: Path) -> None:
    """GIVEN an item that reverted a file whose name is not UTF-8
    WHEN the proof is written
    THEN writing succeeds and the proof names the file with its byte
    escaped
    """
    name = os.fsdecode(b"caf\xe9.txt")
    result = night_run.ItemResult(
        item="item",
        status="parked",
        discarded=night_run.Discarded(files=[name]),
    )

    proof = night_run.write_proof(tmp_path / "item", result)

    assert "caf\\udce9.txt" in proof.read_text(encoding="utf-8")


class TimeoutRecordingRunner(FakeRunner):
    """Records the timeout each command was given."""

    def __init__(self) -> None:
        """Answer every command with exit 0."""
        super().__init__({})
        self.timeouts: dict[str, int] = {}

    def run(self, command, cwd=None, timeout=0, env=None):
        self.timeouts[shlex.join(command)] = timeout
        return super().run(command, cwd=cwd, timeout=timeout, env=env)


class TestHandoffCommandsAreBounded:
    """One hung test run must not wedge an unattended night."""

    def test_evidence_setup_and_full_suite_carry_a_timeout(
        self, tmp_path: Path
    ) -> None:
        runner = TimeoutRecordingRunner()
        night_run.run_task(
            task(), HANDOFF, tmp_path, runner, babysitter=lambda **_: ("PASS", "", "")
        )
        evidence_timeout = runner.timeouts["pytest -q"]
        night_run._prepare_worktree(runner, tmp_path, tmp_path / "wt", HANDOFF)
        night_run._final_full_suite(runner, tmp_path, HANDOFF)

        assert evidence_timeout > 0
        assert runner.timeouts["uv sync"] > 0
        assert runner.timeouts["pytest -q"] > 0

    def test_the_budget_sets_the_command_timeout(self, tmp_path: Path) -> None:
        runner = TimeoutRecordingRunner()
        handoff = replace(HANDOFF, budget={**HANDOFF.budget, "command_timeout_s": 42})
        night_run._final_full_suite(runner, tmp_path, handoff)
        assert runner.timeouts["pytest -q"] == 42
