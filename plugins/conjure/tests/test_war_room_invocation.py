"""Tests for War Room expert invocation and external calls.

Tests expert invocation:
- External command invocation
- Haiku fallback for unavailable experts
- Parallel invocation error handling
- Native seats, answered by a responder or recorded as unanswered
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from scripts.war_room import (
    EXPERT_CONFIGS,
    ExpertConfig,
    WarRoomOrchestrator,
    WarRoomSession,
    check_expert_availability,
    clear_availability_cache,
    experts,
    get_fallback_notice,
    get_haiku_command,
)
from scripts.war_room.experts import _expert_availability, _haiku_fallback_notices
from scripts.war_room.orchestrator import ExpertFailureNote


async def _answer(expert: ExpertConfig, prompt: str) -> str:
    return f"{expert.role} answers"


class TestExternalInvocation:
    """Test external expert invocation and error handling."""

    @pytest.fixture
    def orchestrator(self, tmp_path: Path) -> WarRoomOrchestrator:
        """Create orchestrator with temp Strategeion path."""
        return WarRoomOrchestrator(strategeion_path=tmp_path)

    @pytest.mark.asyncio
    async def test_invoke_external_command_not_found(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """External invocation handles command not found gracefully."""
        fake_expert = ExpertConfig(
            role="Fake Expert",
            service="fake",
            model="fake-model",
            description="Test expert",
            phases=["test"],
            command=["nonexistent_command_12345", "-p"],
        )

        result = await orchestrator._invoke_external(fake_expert, "test prompt")

        assert "[Fake Expert command not found" in result

    @pytest.mark.asyncio
    async def test_invoke_external_timeout(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """External invocation handles timeout."""
        # Use sleep command that will timeout
        fake_expert = ExpertConfig(
            role="Slow Expert",
            service="test",
            model="test-model",
            description="Slow test expert",
            phases=["test"],
            command=["sleep", "200"],
        )

        def _time_out(coro, **_kwargs):
            # Close the awaitable the way a real timeout cancels it; left
            # open, it is reported as never awaited.
            coro.close()
            raise TimeoutError

        with patch.object(asyncio, "wait_for", side_effect=_time_out):
            result = await orchestrator._invoke_external(fake_expert, "test")

        assert "[Slow Expert timed out" in result

    @pytest.mark.asyncio
    async def test_a_native_seat_without_a_responder_is_unanswered(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """No responder means no answer, and nothing is sealed for the seat.

        The seat used to return a fixed placeholder string, which the DAG
        sealed and synthesis read as the Supreme Commander's decision.
        """
        session = WarRoomSession(session_id="native-test", problem_statement="x")

        result = await orchestrator._invoke_expert(
            "supreme_commander", "test prompt", session, "synthesis"
        )

        assert result is None
        assert not session.merkle_dag.nodes
        note = session.artifacts["expert_failures"]["synthesis:supreme_commander"]
        assert "native_responder" in note

    @pytest.mark.asyncio
    async def test_a_native_seat_is_answered_by_the_responder(
        self, tmp_path: Path
    ) -> None:
        """The responder gets the seat and its prompt, and its answer is sealed."""
        asked: list[tuple[str, str]] = []

        async def respond(expert: ExpertConfig, prompt: str) -> str:
            asked.append((expert.role, prompt))
            return "Adopt COA-2."

        orchestrator = WarRoomOrchestrator(
            strategeion_path=tmp_path, native_responder=respond
        )
        session = WarRoomSession(session_id="native-ok", problem_statement="x")

        result = await orchestrator._invoke_expert(
            "supreme_commander", "decide", session, "synthesis"
        )

        assert result == "Adopt COA-2."
        assert asked == [("Supreme Commander", "decide")]
        (node,) = session.merkle_dag.nodes.values()
        assert node.content == "Adopt COA-2."
        assert node.expert_role == "Supreme Commander"

    @pytest.mark.asyncio
    async def test_native_expert_is_recorded_as_native_by_default(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The script cannot know which model the orchestrating session runs.

        Under Cursor, Codex or a non-Claude model, recording claude-opus
        would seal a false attribution into the DAG.
        """
        monkeypatch.delenv("WAR_ROOM_NATIVE_MODEL", raising=False)
        orchestrator = WarRoomOrchestrator(
            strategeion_path=tmp_path, native_responder=_answer
        )
        session = WarRoomSession(session_id="n1", problem_statement="x")

        await orchestrator._invoke_expert(
            "supreme_commander", "p", session, "synthesis"
        )

        (node,) = session.merkle_dag.nodes.values()
        assert node.expert_model == "native"

    @pytest.mark.asyncio
    async def test_native_expert_records_the_session_supplied_model(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A session that knows its own model can say so."""
        monkeypatch.setenv("WAR_ROOM_NATIVE_MODEL", "gpt-5.5")
        orchestrator = WarRoomOrchestrator(
            strategeion_path=tmp_path, native_responder=_answer
        )
        session = WarRoomSession(session_id="n2", problem_statement="x")

        await orchestrator._invoke_expert("chief_strategist", "p", session, "coa")

        (node,) = session.merkle_dag.nodes.values()
        assert node.expert_model == "gpt-5.5"

    @pytest.mark.asyncio
    async def test_invoke_external_nonzero_return(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """External invocation handles non-zero return code."""
        # Use 'false' command which returns exit code 1
        fake_expert = ExpertConfig(
            role="Failing Expert",
            service="test",
            model="test-model",
            description="Test expert that fails",
            phases=["test"],
            command=["false"],
        )

        result = await orchestrator._invoke_external(fake_expert, "test prompt")
        assert "[Failing Expert failed:" in result

    @pytest.mark.asyncio
    async def test_invoke_external_general_exception(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """External invocation handles general exceptions."""
        fake_expert = ExpertConfig(
            role="Error Expert",
            service="test",
            model="test-model",
            description="Test expert",
            phases=["test"],
            command=["echo", "test"],
        )

        # Mock create_subprocess_exec to raise a general exception
        with patch(
            "asyncio.create_subprocess_exec",
            side_effect=OSError("Simulated OS error"),
        ):
            result = await orchestrator._invoke_external(fake_expert, "test")
            assert "[Error Expert error:" in result

    @pytest.mark.asyncio
    async def test_invoke_expert_external_service(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """_invoke_expert calls _invoke_external for non-native services when available."""
        session = WarRoomSession(
            session_id="external-test",
            problem_statement="Test external invocation",
        )

        # Mock availability to return True (expert is available)
        with patch(
            "scripts.war_room.experts.check_expert_availability",
            new_callable=AsyncMock,
            return_value=True,
        ):
            with patch.object(
                orchestrator, "_invoke_external", new_callable=AsyncMock
            ) as mock_external:
                mock_external.return_value = "External response"

                # Scout is an external service (qwen)
                result = await orchestrator._invoke_expert(
                    "scout", "test prompt", session, "intel"
                )

                mock_external.assert_called_once()
                assert result == "External response"

    @pytest.mark.asyncio
    async def test_invoke_external_successful_stdout(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """External invocation returns decoded stdout on success."""
        # Use echo command which succeeds and outputs
        fake_expert = ExpertConfig(
            role="Echo Expert",
            service="test",
            model="test-model",
            description="Test expert",
            phases=["test"],
            command=["echo", "hello world"],
        )

        result = await orchestrator._invoke_external(fake_expert, "")
        assert "hello world" in result


class TestParallelInvocation:
    """Test parallel expert invocation."""

    @pytest.fixture
    def orchestrator(self, tmp_path: Path) -> WarRoomOrchestrator:
        """Create orchestrator with temp Strategeion path."""
        return WarRoomOrchestrator(strategeion_path=tmp_path)

    @pytest.mark.asyncio
    async def test_invoke_parallel_handles_exceptions(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """Parallel invocation handles individual expert failures."""
        session = WarRoomSession(
            session_id="parallel-error-test",
            problem_statement="Test parallel errors",
        )

        async def mock_invoke_expert(
            expert_key: str, _prompt: str, _session: WarRoomSession, _phase: str
        ) -> str:
            if expert_key == "chief_strategist":
                raise RuntimeError("Simulated failure")
            return f"Success from {expert_key}"

        with patch.object(
            orchestrator, "_invoke_expert", side_effect=mock_invoke_expert
        ):
            results = await orchestrator._invoke_parallel(
                ["chief_strategist", "red_team"],
                {"default": "test prompt"},
                session,
                "test",
            )

        # A failure is not an opinion: phases and the Borda count never see
        # it, and the session records it instead (CNJ-9).
        assert "chief_strategist" not in results
        assert "Success from red_team" in results["red_team"]
        assert (
            "Simulated failure"
            in session.artifacts["expert_failures"]["test:chief_strategist"]
        )

    @pytest.mark.asyncio
    async def test_invoke_parallel_keeps_failure_notes_out_of_results(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """A `[Role command not found]` note was counted as a ballot (CNJ-9)."""
        session = WarRoomSession(session_id="note", problem_statement="x")

        async def run(_cmd: object, label: str, *_args: object) -> str:
            if label == "Scout":
                return ExpertFailureNote("[Scout command not found: qwen]")
            return "1. A - best"

        with (
            patch(
                "scripts.war_room.experts.check_expert_availability",
                new=AsyncMock(return_value=True),
            ),
            patch.object(orchestrator, "_run_subprocess", side_effect=run),
        ):
            results = await orchestrator._invoke_parallel(
                ["scout", "red_team"], {"default": "p"}, session, "voting"
            )

        assert list(results) == ["red_team"]
        assert "voting:scout" in session.artifacts["expert_failures"]

    @pytest.mark.asyncio
    async def test_invoke_parallel_skips_unknown_experts(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """Parallel invocation skips experts not in EXPERT_CONFIGS."""
        session = WarRoomSession(
            session_id="skip-unknown-test",
            problem_statement="Test unknown experts",
        )

        with patch.object(
            orchestrator, "_invoke_expert", new_callable=AsyncMock
        ) as mock_invoke:
            mock_invoke.return_value = "test result"

            results = await orchestrator._invoke_parallel(
                ["chief_strategist", "unknown_expert_xyz"],
                {"default": "test prompt"},
                session,
                "test",
            )

        # Only known expert should be invoked
        assert mock_invoke.call_count == 1
        assert "chief_strategist" in results
        assert "unknown_expert_xyz" not in results

    @pytest.mark.asyncio
    async def test_invoke_parallel_non_string_result(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """Parallel invocation converts non-string results to string."""
        session = WarRoomSession(
            session_id="non-string-test",
            problem_statement="Test non-string results",
        )

        async def mock_invoke_expert(
            _expert_key: str, _prompt: str, _session: WarRoomSession, _phase: str
        ) -> int:
            # Return an integer instead of string
            return 42

        with patch.object(
            orchestrator, "_invoke_expert", side_effect=mock_invoke_expert
        ):
            results = await orchestrator._invoke_parallel(
                ["chief_strategist"],
                {"default": "test prompt"},
                session,
                "test",
            )

        # Non-string result should be converted to string
        assert results["chief_strategist"] == "42"


class TestHaikuFallback:
    """Test Haiku fallback for unavailable external LLMs."""

    @pytest.fixture
    def orchestrator(self, tmp_path: Path) -> WarRoomOrchestrator:
        """Create orchestrator with temp Strategeion path."""
        return WarRoomOrchestrator(strategeion_path=tmp_path)

    def test_clear_availability_cache(self) -> None:
        """Availability cache can be cleared."""
        # Populate cache
        _expert_availability["test:model"] = True
        _haiku_fallback_notices.append("test notice")

        clear_availability_cache()

        assert len(_expert_availability) == 0
        assert len(_haiku_fallback_notices) == 0

    def test_get_fallback_notice_empty(self) -> None:
        """get_fallback_notice returns empty string when no fallbacks."""
        clear_availability_cache()
        assert get_fallback_notice() == ""

    def test_get_fallback_notice_with_notices(self) -> None:
        """get_fallback_notice formats notices when present."""
        clear_availability_cache()
        _haiku_fallback_notices.append("Scout (coder-model) unavailable, using Haiku")
        _haiku_fallback_notices.append("Red Team (gemini) unavailable, using Haiku")

        notice = get_fallback_notice()

        assert "External LLM Fallbacks" in notice
        assert "Scout" in notice
        assert "Red Team" in notice

    def test_get_haiku_command_with_claude(self) -> None:
        """get_haiku_command returns claude command when available."""
        with patch("shutil.which") as mock_which:
            mock_which.return_value = "/usr/local/bin/claude"
            cmd = get_haiku_command()
            assert cmd == ["claude", "--model", "claude-haiku-5-5", "-p"]

    def test_get_haiku_command_not_found(self) -> None:
        """get_haiku_command raises when claude not available."""
        with patch("shutil.which", return_value=None):
            with pytest.raises(FileNotFoundError, match="Claude CLI not found"):
                get_haiku_command()

    @pytest.mark.asyncio
    async def test_expert_availability_caches_result(self) -> None:
        """check_expert_availability caches results to avoid repeated probes."""
        clear_availability_cache()
        expert = EXPERT_CONFIGS["scout"]

        # Mock subprocess to fail
        with patch(
            "asyncio.create_subprocess_exec",
            side_effect=FileNotFoundError("command not found"),
        ):
            result1 = await check_expert_availability(expert)
            result2 = await check_expert_availability(expert)

        assert result1 is False
        assert result2 is False
        # Should only have called once (cached)
        assert f"{expert.service}:{expert.model}" in _expert_availability

    @pytest.mark.asyncio
    async def test_expert_availability_native_always_available(self) -> None:
        """Native experts are always reported as available."""
        clear_availability_cache()
        expert = EXPERT_CONFIGS["supreme_commander"]

        result = await check_expert_availability(expert)
        assert result is True

    @pytest.mark.asyncio
    async def test_invoke_expert_uses_fallback_when_unavailable(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """_invoke_expert falls back to Haiku when external expert unavailable."""
        clear_availability_cache()

        session = WarRoomSession(
            session_id="fallback-test",
            problem_statement="Test fallback",
        )

        # Mock availability to return False
        with patch(
            "scripts.war_room.experts.check_expert_availability",
            new_callable=AsyncMock,
            return_value=False,
        ):
            # Mock Haiku fallback to return success
            with patch.object(
                orchestrator,
                "_invoke_haiku_fallback",
                new_callable=AsyncMock,
                return_value="Haiku fallback response",
            ):
                result = await orchestrator._invoke_expert(
                    "scout", "test prompt", session, "intel"
                )

        assert result == "Haiku fallback response"
        assert any("Scout" in n for n in _haiku_fallback_notices)

        # Verify model recorded is Haiku, not original
        node = list(session.merkle_dag.nodes.values())[0]
        assert node.expert_model == "claude-haiku-5-5"

    @pytest.mark.asyncio
    async def test_invoke_haiku_fallback_prepends_role(
        self, orchestrator: WarRoomOrchestrator
    ) -> None:
        """_invoke_haiku_fallback prepends role context to prompt."""
        fake_expert = ExpertConfig(
            role="Test Expert",
            service="test",
            model="test-model",
            description="Expert for testing",
            phases=["test"],
            command=["test"],
        )

        # Capture the command that would be executed
        captured_cmd = []

        async def mock_subprocess(*args, **_kwargs):
            captured_cmd.extend(args)

            class MockProcess:
                returncode = 0

                async def communicate(self):
                    return (b"test response", b"")

            return MockProcess()

        # wait_for is left real: the mock answers at once, and a stand-in
        # that returned the coroutine unawaited made the call fail after
        # the command was captured, which this test could not see.
        with patch("shutil.which", return_value="/usr/local/bin/claude"):
            with patch("asyncio.create_subprocess_exec", side_effect=mock_subprocess):
                result = await orchestrator._invoke_haiku_fallback(
                    fake_expert, "original prompt"
                )

        assert result is not None and "test response" in result

        # The prompt should contain role prefix
        prompt_arg = captured_cmd[-1]
        assert "Test Expert" in prompt_arg
        assert "Expert for testing" in prompt_arg
        assert "original prompt" in prompt_arg


@pytest.mark.asyncio
async def test_failed_expert_is_not_recorded_as_a_contribution(
    tmp_path: Path,
) -> None:
    """A provider failure is not sealed into the audit DAG (CNJ-9).

    Its error note was recorded as the expert's answer.
    """
    orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
    session = WarRoomSession(session_id="fail", problem_statement="x")
    with (
        patch(
            "scripts.war_room.experts.check_expert_availability",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch(
            "asyncio.create_subprocess_exec",
            new_callable=AsyncMock,
            side_effect=FileNotFoundError("qwen"),
        ),
    ):
        result = await orchestrator._invoke_expert("scout", "p", session, "intel")

    assert result is None
    assert session.artifacts["expert_failures"]["intel:scout"].startswith("[")
    assert session.merkle_dag.nodes == {}


@pytest.mark.parametrize(
    ("expert_key", "tail"),
    [
        ("intelligence_officer", ["--prompt=-v"]),  # gemini, flag provider
        ("scout", ["--prompt=-v"]),  # qwen
    ],
)
async def test_dash_leading_prompt_is_escaped_like_the_registry(
    tmp_path: Path, expert_key: str, tail: list[str]
) -> None:
    """A raw `-v` after `-p` was read as a CLI flag (CNJ-15)."""
    orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
    session = WarRoomSession(session_id="dash", problem_statement="x")
    with (
        patch(
            "scripts.war_room.experts.check_expert_availability",
            new_callable=AsyncMock,
            return_value=True,
        ),
        patch(
            "asyncio.create_subprocess_exec",
            new_callable=AsyncMock,
            side_effect=FileNotFoundError("cli"),
        ) as spawn,
    ):
        await orchestrator._invoke_expert(expert_key, "-v", session, "intel")

    argv = list(spawn.call_args.args)
    assert argv[-len(tail) :] == tail
    assert "-p" not in argv[-2:]


async def test_availability_probe_bills_no_completion() -> None:
    """The probe was a billed "respond with 'ok'" completion (CNJ-10)."""
    expert = EXPERT_CONFIGS["intelligence_officer"]  # gemini
    _expert_availability.clear()
    with (
        patch(
            "scripts.war_room.experts.verify_service",
            return_value=(False, ["Command 'gemini' not found"]),
        ) as verify,
        patch("asyncio.create_subprocess_exec", new_callable=AsyncMock) as spawn,
    ):
        available = await check_expert_availability(expert)

    assert available is False
    verify.assert_called_once()
    spawn.assert_not_called()


async def test_a_raising_availability_check_reads_as_unavailable() -> None:
    """The billed probe caught RuntimeError; the registry check must too (CNJ-10)."""
    _expert_availability.clear()
    with patch(
        "scripts.war_room.experts.verify_service", side_effect=RuntimeError("boom")
    ):
        assert await check_expert_availability(EXPERT_CONFIGS["scout"]) is False


class TestFallbackWithoutClaude:
    """Feature: the fallback seat can be any model CLI.

    WAR_ROOM_FALLBACK_CMD replaces Claude Haiku, so a War Room run under
    another host does not need the claude CLI installed.
    """

    def test_the_named_command_is_used_and_recorded(self, monkeypatch) -> None:
        """The command runs, and the record names its model."""
        monkeypatch.setenv(experts.FALLBACK_CMD_ENV, "llm -m small-model")
        monkeypatch.setenv(experts.FALLBACK_MODEL_ENV, "small-model")
        with patch("shutil.which", return_value="/usr/bin/llm"):
            assert experts.get_haiku_command() == ["llm", "-m", "small-model"]
        assert experts.fallback_model() == "small-model"

    def test_a_missing_command_names_the_variable(self, monkeypatch) -> None:
        """A command not on PATH says which setting named it."""
        monkeypatch.setenv(experts.FALLBACK_CMD_ENV, "nope --flag")
        with patch("shutil.which", return_value=None):
            with pytest.raises(FileNotFoundError, match="WAR_ROOM_FALLBACK_CMD"):
                experts.get_haiku_command()

    def test_an_unparseable_command_is_reported(self, monkeypatch) -> None:
        """A command line that cannot be split is reported."""
        monkeypatch.setenv(experts.FALLBACK_CMD_ENV, 'llm "unclosed')
        with pytest.raises(FileNotFoundError, match="cannot be parsed"):
            experts.get_haiku_command()

    def test_without_the_variable_the_model_is_haiku(self, monkeypatch) -> None:
        """Without the setting the fallback stays Claude Haiku."""
        monkeypatch.delenv(experts.FALLBACK_CMD_ENV, raising=False)
        assert experts.fallback_model() == experts.CLAUDE_HAIKU

    def test_a_command_without_a_model_name_is_recorded_as_itself(
        self, monkeypatch
    ) -> None:
        """The record says what answered, not that something did."""
        monkeypatch.setenv(experts.FALLBACK_CMD_ENV, " ollama run llama3.2 ")
        assert experts.fallback_model() == "ollama run llama3.2"

    async def test_the_fallback_model_is_recorded_as_the_author(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        """Crediting Haiku with another model's answer falsifies the record."""
        monkeypatch.setenv(experts.FALLBACK_CMD_ENV, "echo -n")
        monkeypatch.setenv(experts.FALLBACK_MODEL_ENV, "small-model")
        clear_availability_cache()
        orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
        session = WarRoomSession(session_id="custom", problem_statement="x")
        with patch(
            "scripts.war_room.experts.check_expert_availability",
            new=AsyncMock(return_value=False),
        ):
            result = await orchestrator._invoke_expert("scout", "p", session, "intel")

        assert result is not None and "acting as the Scout" in result
        (node,) = session.merkle_dag.nodes.values()
        assert node.expert_model == "small-model"
        assert "using small-model as fallback" in get_fallback_notice()

    @pytest.mark.parametrize("command", ["false", "nosuch-cli-12345", 'x "unclosed'])
    async def test_a_failure_note_names_the_fallback_that_failed(
        self, tmp_path: Path, monkeypatch, command: str
    ) -> None:
        """A note saying Haiku sends the reader to the wrong CLI."""
        monkeypatch.setenv(experts.FALLBACK_CMD_ENV, command)
        monkeypatch.setenv(experts.FALLBACK_MODEL_ENV, "small-model")
        orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
        note = await orchestrator._invoke_haiku_fallback(EXPERT_CONFIGS["scout"], "p")
        assert isinstance(note, ExpertFailureNote)
        assert "small-model fallback" in note
        assert "Haiku" not in note


async def test_an_expert_cli_does_not_inherit_an_open_stdin(tmp_path: Path) -> None:
    """``llm`` reads stdin when it is not a terminal, and a pipe may never close."""
    orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
    read_end, write_end = os.pipe()
    saved = os.dup(0)
    os.dup2(read_end, 0)
    try:
        with patch("scripts.war_room.orchestrator._SUBPROCESS_TIMEOUT_SECONDS", 5):
            result = await orchestrator._run_subprocess(["cat"], "x", "missing")
    finally:
        os.dup2(saved, 0)
        for fd in (saved, read_end, write_end):
            os.close(fd)
    assert result == ""


def test_exported_settings_do_not_reach_the_tests() -> None:
    """A developer who exports the README's variables still gets a green suite."""
    probe = f"{__file__}::TestHaikuFallback"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--override-ini=addopts=", probe],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, experts.FALLBACK_CMD_ENV: "false"},
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout
