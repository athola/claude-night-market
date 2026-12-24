"""Tests for ``python -m scripts.war_room``, the War Room entry point.

The end-to-end tests put a fake ``gemini`` on PATH and let the real
argv building, registry environment and subprocess call run. Only the
registry's availability check is replaced, because it would otherwise
need a real credential.
"""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from scripts.war_room import WarRoomOrchestrator, WarRoomSession
from scripts.war_room import __main__ as cli

PLUGIN_ROOT = Path(__file__).resolve().parents[1]

_FAKE_GEMINI = """#!/bin/sh
printf 'FAKE'; for a in "$@"; do printf ' [%s]' "$a"; done; echo
"""


@pytest.fixture
def fake_gemini(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Put a gemini that echoes its argv first on PATH."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "gemini"
    exe.write_text(_FAKE_GEMINI)
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    return exe


def _available_only(*services: str):
    """Patch the registry check so only ``services`` read as available."""

    def verify(service):
        if service.name in services:
            return True, []
        return False, [f"Command '{service.command}' not found"]

    return patch("scripts.war_room.experts.verify_service", side_effect=verify)


def _run(capsys: pytest.CaptureFixture[str], argv: list[str]) -> tuple[int, dict]:
    code = cli.main(argv)
    return code, json.loads(capsys.readouterr().out)


class TestConsult:
    """Feature: a session asks external seats through one command."""

    def test_answers_failures_and_unavailable_seats_are_kept_apart(
        self,
        fake_gemini: Path,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Scenario: one seat answers and one cannot be reached.

        Given gemini is reachable and qwen is not
        When red_team and scout are consulted
        Then red_team's answer comes back with its model
        And scout is reported unavailable, not answered by Haiku
        And the exit code says the panel is short
        """
        prompt = tmp_path / "prompt.txt"
        prompt.write_text("Is this sound?")
        with _available_only("gemini"):
            code, out = _run(
                capsys,
                [
                    "consult",
                    "--seat",
                    "red_team",
                    "--seat",
                    "scout",
                    "--prompt-file",
                    str(prompt),
                ],
            )

        assert code == 1
        assert out["answers"]["red_team"]["model"] == "gemini-3.8-flash"
        assert "[Is this sound?]" in out["answers"]["red_team"]["text"]
        assert "scout" not in out["answers"]
        assert "qwen" in out["unavailable"]["scout"]
        assert out["fallback_notice"] == ""

    def test_every_seat_answering_exits_zero(
        self,
        fake_gemini: Path,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A seat named twice is asked once and counted once."""
        prompt = tmp_path / "p.txt"
        prompt.write_text("-v")
        with _available_only("gemini"):
            code, out = _run(
                capsys,
                [
                    "consult",
                    "--seat",
                    "red_team",
                    "--seat",
                    "red_team",
                    "--prompt-file",
                    str(prompt),
                ],
            )

        assert code == 0
        # A dash-leading prompt still reaches gemini as data.
        assert "[--prompt=-v]" in out["answers"]["red_team"]["text"]

    def test_haiku_fallback_runs_only_when_asked_and_is_labeled(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Scenario: an unreachable seat with --allow-haiku-fallback.

        The answer names Haiku as its model, so it cannot be passed off
        as the external provider's view.
        """
        prompt = tmp_path / "p.txt"
        prompt.write_text("Is this sound?")
        with (
            _available_only(),
            patch(
                "scripts.war_room.orchestrator.get_haiku_command",
                return_value=["echo"],
            ),
        ):
            code, out = _run(
                capsys,
                [
                    "consult",
                    "--seat",
                    "scout",
                    "--allow-haiku-fallback",
                    "--prompt-file",
                    str(prompt),
                ],
            )

        assert code == 0
        assert out["answers"]["scout"]["model"].startswith("claude-haiku")
        assert "Haiku as fallback" in out["fallback_notice"]

    def test_the_help_names_the_configured_fallback(
        self, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The flag keeps its name, and its help says which model answers."""
        monkeypatch.setenv("WAR_ROOM_FALLBACK_CMD", "local-llm --top 90%s")
        monkeypatch.setenv("COLUMNS", "200")
        with pytest.raises(SystemExit):
            cli.main(["consult", "--help"])
        assert "local-llm --top 90%s" in " ".join(capsys.readouterr().out.split())

    def test_a_failed_provider_is_a_failure_not_an_answer(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A provider that exits non-zero lands in failures."""
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        exe = bin_dir / "gemini"
        exe.write_text("#!/bin/sh\necho quota >&2\nexit 3\n")
        exe.chmod(0o755)
        prompt = tmp_path / "p.txt"
        prompt.write_text("Is this sound?")
        with (
            patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}/usr/bin:/bin"}),
            _available_only("gemini"),
        ):
            code, out = _run(
                capsys,
                ["consult", "--seat", "red_team", "--prompt-file", str(prompt)],
            )

        assert code == 1
        assert out["answers"] == {}
        assert "quota" in out["failures"]["consult:red_team"]

    @pytest.mark.parametrize(
        ("seat", "message"),
        [("chief_strategist", "native seat"), ("nobody", "unknown seat")],
    )
    def test_seats_this_script_cannot_answer_are_refused(
        self,
        seat: str,
        message: str,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """The session answers native seats; an unknown key is a typo."""
        prompt = tmp_path / "p.txt"
        prompt.write_text("x")
        code = cli.main(["consult", "--seat", seat, "--prompt-file", str(prompt)])

        assert code == 2
        assert message in capsys.readouterr().err

    def test_an_empty_prompt_is_refused(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An empty prompt would spend a provider call on nothing."""
        prompt = tmp_path / "p.txt"
        prompt.write_text("  \n")
        code = cli.main(["consult", "--seat", "red_team", "--prompt-file", str(prompt)])

        assert code == 2
        assert "empty" in capsys.readouterr().err

    def test_consulting_writes_nothing_under_home(
        self,
        fake_gemini: Path,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """Constructing the orchestrator created ~/.claude/... on every call."""
        home = tmp_path / "home"
        home.mkdir()
        monkeypatch.setenv("HOME", str(home))
        prompt = tmp_path / "p.txt"
        prompt.write_text("x")
        with _available_only("gemini"):
            cli.main(["consult", "--seat", "red_team", "--prompt-file", str(prompt)])
        capsys.readouterr()

        assert list(home.iterdir()) == []


class TestPanel:
    """Feature: see who sits on a panel before convening it."""

    def test_lightweight_panel_reports_availability_without_a_model_call(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Native seats carry no availability; external seats say why not."""
        with (
            _available_only(),
            patch("asyncio.create_subprocess_exec", new_callable=AsyncMock) as spawn,
        ):
            code, rows = _run(capsys, ["panel"])

        assert code == 0
        seats = {row["seat"]: row for row in rows}
        assert set(seats) == {"supreme_commander", "chief_strategist", "red_team"}
        assert "available" not in seats["supreme_commander"]
        assert seats["red_team"]["available"] is False
        assert "gemini" in seats["red_team"]["reason"]
        spawn.assert_not_called()


class TestTally:
    """Feature: Borda-count ballots the same way the orchestrator does."""

    def test_ranking_follows_borda_scores(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Two first places for COA_B beat one for COA_A."""
        ballots = tmp_path / "b.json"
        ballots.write_text(
            json.dumps(
                {
                    "a": "1. COA_B - best\n2. COA_A - ok\n3. COA_C - no",
                    "b": "1. COA_B - x\n2. COA_C - y\n3. COA_A - z",
                    "c": "1. COA_A - x\n2. COA_B - y\n3. COA_C - z",
                }
            )
        )
        code, out = _run(
            capsys, ["tally", "--ballots", str(ballots), "COA_A", "COA_B", "COA_C"]
        )

        assert code == 0
        assert out["scores"] == {"COA_A": 6, "COA_B": 8, "COA_C": 4}
        assert out["ranking"] == ["COA_B", "COA_A", "COA_C"]
        assert out["ties"] == []

    def test_a_tie_is_reported_not_broken_by_argument_order(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A 3-3 split ranked COA_A first only because it was named first."""
        ballots = tmp_path / "b.json"
        ballots.write_text(
            json.dumps({"a": "1. COA_B - x\n2. COA_A - y", "b": "1. COA_A\n2. COA_B"})
        )
        _, out = _run(capsys, ["tally", "--ballots", str(ballots), "COA_A", "COA_B"])

        assert out["ties"] == [["COA_A", "COA_B"]]

    def test_ballots_that_are_not_text_are_refused(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A list of ballots has no voter names to report."""
        ballots = tmp_path / "b.json"
        ballots.write_text(json.dumps(["1. COA_A"]))
        assert cli.main(["tally", "--ballots", str(ballots), "COA_A"]) == 2


class TestUnreadableInput:
    """Exit 1 means a seat did not answer, so bad input must not exit 1."""

    @pytest.mark.parametrize("content", [None, b"\xff\xfe\x00bad"])
    def test_an_unreadable_prompt_file_is_a_usage_error(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        content: bytes | None,
    ) -> None:
        """GIVEN a prompt file that is missing or not text THEN exit 2 names it."""
        prompt = tmp_path / "prompt.txt"
        if content is not None:
            prompt.write_bytes(content)
        argv = ["consult", "--seat", "intelligence_officer"]
        assert cli.main([*argv, "--prompt-file", str(prompt)]) == 2
        assert str(prompt) in capsys.readouterr().err

    @pytest.mark.parametrize("content", [None, b"\xff\xfe\x00bad", b"not json"])
    def test_unreadable_ballots_are_a_usage_error(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
        content: bytes | None,
    ) -> None:
        """GIVEN ballots that are missing, not text or not JSON THEN exit 2."""
        ballots = tmp_path / "ballots.json"
        if content is not None:
            ballots.write_bytes(content)
        assert cli.main(["tally", "--ballots", str(ballots), "COA_A"]) == 2
        assert str(ballots) in capsys.readouterr().err


class TestSuggest:
    """Feature: the keyword check is callable from a shell."""

    def test_strategic_message_is_suggested(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """A multi-option architecture question clears the default bar."""
        code, out = _run(
            capsys,
            ["suggest", "Should we pick microservices or monolith? A major choice."],
        )

        assert code == 0
        assert out["suggest"] is True


def test_a_failure_printed_on_stdout_keeps_its_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """claude-glm prints "'claude' command not found" on stdout and exits 1.

    The note carried only stderr, so it read "failed: " with no reason.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "gemini"
    exe.write_text("#!/bin/sh\necho \"'claude' command not found\"\nexit 1\n")
    exe.chmod(0o755)
    prompt = tmp_path / "p.txt"
    prompt.write_text("x")
    with (
        patch.dict(os.environ, {"PATH": f"{bin_dir}{os.pathsep}/usr/bin:/bin"}),
        _available_only("gemini"),
    ):
        _, out = _run(
            capsys, ["consult", "--seat", "red_team", "--prompt-file", str(prompt)]
        )

    assert "command not found" in out["failures"]["consult:red_team"]


def test_module_runs_from_another_plugin_through_cd(tmp_path: Path) -> None:
    """The form attune would use: cd into conjure, then run the module.

    The repository root and plugins/attune each have their own scripts/
    package, so `python3 -m scripts.war_room` from either one fails.
    """
    attune = PLUGIN_ROOT.parent / "attune"
    result = subprocess.run(  # nosec B603 B607
        [
            "sh",
            "-c",
            'cd "$PLUGIN/../conjure" && python3 -m scripts.war_room --help',
        ],
        cwd=attune,
        env={**os.environ, "PLUGIN": str(attune)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "consult" in result.stdout


def test_module_runs_from_the_plugin_root() -> None:
    """``python -m scripts.war_room --help`` works with a bare interpreter."""
    result = subprocess.run(  # nosec B603
        [sys.executable, "-m", "scripts.war_room", "--help"],
        cwd=PLUGIN_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    for command in ("panel", "consult", "tally", "suggest"):
        assert command in result.stdout


async def test_glm_dash_leading_prompt_reaches_claude_as_data(
    tmp_path: Path,
) -> None:
    """``ccgd --model M -p -v`` printed a version and exited 0.

    The GLM wrapper has no registry prompt flag, so the prompt was
    appended raw and a dash-leading one was parsed as a claude option.
    """
    orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
    session = WarRoomSession(session_id="dash", problem_statement="x")
    with (
        patch(
            "scripts.war_room.experts.check_expert_availability",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch(
            "scripts.war_room.experts.shutil.which",
            side_effect=lambda name: "/bin/ccgd" if name == "ccgd" else None,
        ),
        patch(
            "asyncio.create_subprocess_exec",
            new_callable=AsyncMock,
            side_effect=FileNotFoundError("cli"),
        ) as spawn,
    ):
        await orchestrator._invoke_expert("field_tactician", "-v", session, "coa")

    argv = list(spawn.call_args.args)
    assert argv[-2:] == ["--", "-v"]


def test_constructing_the_orchestrator_creates_no_directory(tmp_path: Path) -> None:
    """Persistence makes its own directories; construction should not."""
    target = tmp_path / "strategeion"
    WarRoomOrchestrator(strategeion_path=target)
    assert not target.exists()
