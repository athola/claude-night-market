"""Tests for ``night_run.main``: the gate first, then the walk, then the proof.

``run_item`` and ``write_proof`` had no production caller; the only
thing that ever walked an item was a test. ``main`` is the entry the
watchdog can launch, and it refuses to walk anything the handoff gate
does not admit.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import handoff_gate
import night_run
import pytest

from tests.test_handoff_gate import _DROP, _handoff_doc, write_item
from tests.test_night_run import FakeRunner


def _scripted(**_: object) -> tuple[str, str, str]:
    return ("PASS", "scripted babysitter", "")


class TestTheGateComesFirst:
    """Feature: no valid handoff, no run."""

    def test_a_refused_item_runs_nothing(self, tmp_path: Path) -> None:
        """A directory missing three of the four documents exits with the gate's code."""
        item = tmp_path / "items" / "NS-001"
        item.mkdir(parents=True)
        (item / "handoff.md").write_text(
            "---\nschema: nightshift/handoff@1\nitem: NS-001\n---\n"
        )
        runner = FakeRunner({})
        code = night_run.main(
            ["--item-dir", str(item), "--root", str(tmp_path)],
            runner=runner,
            babysitter=_scripted,
        )
        assert code == handoff_gate.MISSING
        assert runner.calls == []
        assert not (item / "proof.md").exists()


class TestAnAdmittedItemIsWalked:
    """Feature: an item the gate admits is walked and leaves a proof."""

    def test_the_walk_leaves_a_proof(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The known-good item runs commands and writes proof.md beside itself."""
        item = write_item(tmp_path)
        runner = FakeRunner({})
        code = night_run.main(
            ["--item-dir", str(item), "--root", str(tmp_path)],
            runner=runner,
            babysitter=_scripted,
        )
        assert code == 0
        proof = item / "proof.md"
        assert proof.exists()
        assert runner.calls, "the walk never ran a command"
        assert str(proof) in capsys.readouterr().out
        assert "# Proof: NS-001" in proof.read_text()


class TestABrokenWalkIsNotARefusal:
    """Feature: a walk that broke after side effects is told apart from a refusal."""

    def test_a_broken_walk_exits_distinct_code(self, tmp_path: Path) -> None:
        """A failed worktree setup exits with a code no gate refusal uses."""
        item = write_item(tmp_path)
        runner = FakeRunner({"worktree add": (128, "fatal: branch exists")})
        code = night_run.main(
            ["--item-dir", str(item), "--root", str(tmp_path)],
            runner=runner,
            babysitter=_scripted,
        )
        gate_codes = {
            handoff_gate.MISSING,
            handoff_gate.MALFORMED,
            handoff_gate.UNSAFE,
            handoff_gate.INCOHERENT,
        }
        assert code == night_run.WALK_BROKEN_EXIT
        assert code not in gate_codes | {0}
        assert "setup_failed" in (item / "proof.md").read_text()


class TestAMissingKeyNeverReachesTheWalk:
    """Feature: no worktree is cut for a handoff missing a required key."""

    @pytest.mark.parametrize("key", handoff_gate.HANDOFF_REQUIRED_KEYS)
    def test_no_worktree_is_created(self, tmp_path: Path, key: str) -> None:
        item = write_item(tmp_path, **{"handoff.md": _handoff_doc(**{key: _DROP})})
        runner = FakeRunner({})

        code = night_run.main(
            ["--item-dir", str(item), "--root", str(tmp_path)],
            runner=runner,
            babysitter=_scripted,
        )

        assert code == handoff_gate.MALFORMED
        assert not any("worktree" in call for call in runner.calls)
        assert not (item / "proof.md").exists()


def test_the_judge_comes_from_the_environment_then_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """EGREGORE_JUDGE_CMD wins; config.json is next; else the claude CLI."""
    assert night_run._configured_judge(tmp_path) is None
    (tmp_path / ".egregore").mkdir()
    (tmp_path / ".egregore" / "config.json").write_text(
        '{"agent": {"judge_command": ["llm", "-m", "local"]}}'
    )
    assert night_run._configured_judge(tmp_path) == ["llm", "-m", "local"]
    monkeypatch.setenv("EGREGORE_JUDGE_CMD", "other-judge")
    assert night_run._configured_judge(tmp_path) == ["other-judge"]


def _walk_with_the_configured_judge(tmp_path: Path) -> tuple[FakeRunner, str]:
    """Walk one item with no babysitter injected. Returns the runner and proof."""
    item = write_item(tmp_path)
    runner = FakeRunner({"uv run pytest": (1, "1 failed")})
    night_run.main(
        ["--item-dir", str(item), "--root", str(tmp_path)],
        runner=runner,
    )
    return runner, (item / "proof.md").read_text()


def _judge_calls(runner: FakeRunner) -> list[list[str]]:
    return [argv for argv in runner.argv if "You are verifying one task" in argv[-1]]


def test_the_configured_judge_is_the_one_the_walk_calls(tmp_path: Path) -> None:
    (tmp_path / ".egregore").mkdir()
    (tmp_path / ".egregore" / "config.json").write_text(
        '{"agent": {"judge_command": ["llm", "-m", "local"]}}'
    )
    runner, _ = _walk_with_the_configured_judge(tmp_path)
    calls = _judge_calls(runner)
    assert calls
    assert all(argv[:-1] == ["llm", "-m", "local"] for argv in calls)


@pytest.mark.parametrize(
    ("config", "env", "named"),
    [
        ("{not json", None, "config.json"),
        ('{"agent": {"judge_command": "llm -m local"}}', None, "judge_command"),
        ("[]", None, "config.json"),
        ('{"agent": {"judge_command": ["ok"]}}', 'llm "x', "EGREGORE_JUDGE_CMD"),
    ],
)
def test_an_unusable_judge_setting_blocks_and_calls_no_model(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    config: str,
    env: str | None,
    named: str,
) -> None:
    """Falling back to Claude would send the diff where the operator said not to."""
    (tmp_path / ".egregore").mkdir()
    (tmp_path / ".egregore" / "config.json").write_text(config)
    if env is not None:
        monkeypatch.setenv("EGREGORE_JUDGE_CMD", env)
    runner, proof = _walk_with_the_configured_judge(tmp_path)
    assert _judge_calls(runner) == []
    assert "BLOCKED" in proof
    assert named in proof


def test_a_command_does_not_wait_on_an_inherited_stdin(tmp_path: Path) -> None:
    """``llm`` reads stdin when it is not a terminal, and an open pipe never ends."""
    script = "import night_run, sys; r = night_run.SubprocessRunner(); "
    script += "sys.exit(r.run(['cat'], timeout=5).returncode)"
    proc = subprocess.Popen(
        [sys.executable, "-c", script],
        cwd=Path(night_run.__file__).parent,
        stdin=subprocess.PIPE,
    )
    try:
        assert proc.wait(timeout=60) == 0
    finally:
        proc.kill()
        proc.communicate()
