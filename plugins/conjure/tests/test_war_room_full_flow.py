"""Tests for War Room full flow orchestration.

Tests complete orchestration flows:
- Full convene() workflow
- Convene with escalation
- Convene failure handling
- Delphi convene flow
- Hook auto-trigger detection
"""

from __future__ import annotations

from contextlib import ExitStack
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from scripts.war_room import WarRoomOrchestrator
from scripts.war_room.experts import _expert_availability, _haiku_fallback_notices

# Phase method names that get mocked in convene tests
_CONVENE_PHASES = (
    "_phase_intel",
    "_phase_assessment",
    "_phase_coa_development",
    "_should_escalate",
    "_phase_red_team",
    "_phase_voting",
    "_phase_premortem",
    "_phase_synthesis",
)

# convene_delphi lives in delphi.py and calls functions via its own
# module-level imports, so ALL patches must target delphi's namespace.
_DELPHI_PATCHES = {
    "_phase_intel": ("scripts.war_room.delphi.phase_intel", True),
    "_phase_assessment": ("scripts.war_room.delphi.phase_assessment", True),
    "_phase_coa_development": ("scripts.war_room.delphi.phase_coa_development", True),
    "_phase_red_team": ("scripts.war_room.delphi.phase_red_team", True),
    "_phase_voting": ("scripts.war_room.delphi.phase_voting", True),
    "_phase_premortem": ("scripts.war_room.delphi.phase_premortem", True),
    "_phase_synthesis": ("scripts.war_room.delphi.phase_synthesis", True),
    "_compute_convergence": ("scripts.war_room.delphi.compute_convergence", False),
    "_delphi_revision_round": ("scripts.war_room.delphi.delphi_revision_round", True),
}


async def _answer(expert, prompt: str) -> str:
    return f"{expert.role} answers"


@pytest.fixture
def orchestrator(tmp_path: Path) -> WarRoomOrchestrator:
    """Create orchestrator with temp Strategeion path."""
    return WarRoomOrchestrator(strategeion_path=tmp_path, native_responder=_answer)


class TestConveneNeedsANativeResponder:
    """A panel whose native seats cannot answer is refused before it runs.

    Run anyway, every phase pays for the external seats and the session
    reports ``completed`` with a synthesis decision of ``N/A``.
    """

    @pytest.mark.asyncio
    async def test_convene_refuses_without_a_responder(self, tmp_path: Path) -> None:
        """No phase runs and no session is persisted.

        Every phase is mocked, so a missing guard fails here rather than
        reaching the external CLIs.
        """
        orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
        with ExitStack() as stack:
            phases = [
                stack.enter_context(
                    patch.object(orchestrator, name, new_callable=AsyncMock)
                )
                for name in (*_CONVENE_PHASES, "_escalate")
            ]
            with pytest.raises(ValueError, match="native_responder"):
                await orchestrator.convene("x")

        assert not any(phase.called for phase in phases)
        assert orchestrator.list_sessions() == []

    @pytest.mark.asyncio
    async def test_delphi_refuses_without_a_responder(self, tmp_path: Path) -> None:
        """Delphi mode refuses on the same terms, before round one."""
        orchestrator = WarRoomOrchestrator(strategeion_path=tmp_path)
        with ExitStack() as stack:
            phases = [
                stack.enter_context(patch(target, new_callable=AsyncMock))
                for target, is_async in _DELPHI_PATCHES.values()
                if is_async
            ]
            stack.enter_context(
                patch(_DELPHI_PATCHES["_compute_convergence"][0], return_value=1.0)
            )
            with pytest.raises(ValueError, match="native_responder"):
                await orchestrator.convene_delphi("x")

        assert not any(phase.called for phase in phases)


@pytest.fixture
def convene_mocks(orchestrator: WarRoomOrchestrator):
    """Patch all convene phase methods and yield a name-to-mock dict.

    Each phase is patched as an AsyncMock. The caller can
    configure individual mocks via the returned dict.
    """
    with ExitStack() as stack:
        mocks: dict[str, AsyncMock] = {}
        for name in _CONVENE_PHASES:
            mock = stack.enter_context(
                patch.object(
                    orchestrator,
                    name,
                    new_callable=AsyncMock,
                )
            )
            mocks[name] = mock
        # Default: no escalation
        mocks["_should_escalate"].return_value = False
        yield mocks


@pytest.fixture
def delphi_mocks(orchestrator: WarRoomOrchestrator):
    """Patch all functions used by delphi.convene_delphi.

    Since convene_delphi calls functions via its own module-level imports,
    patches must target scripts.war_room.delphi.<func>, not the instance.
    """
    with ExitStack() as stack:
        mocks: dict[str, AsyncMock] = {}
        for name, (module_path, is_async) in _DELPHI_PATCHES.items():
            kw = {"new_callable": AsyncMock} if is_async else {}
            mock = stack.enter_context(patch(module_path, **kw))
            mocks[name] = mock
        yield mocks


# -------------------------------------------------------------------
# Hook auto-trigger detection
# -------------------------------------------------------------------


class TestHookAutoTrigger:
    """Test Phase 4: Hook auto-trigger detection."""

    def test_suggest_war_room_strategic_keywords(self) -> None:
        """Strategic keywords trigger War Room suggestion."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "This is a critical architectural decision with significant "
            "trade-offs. Should we migrate to a new platform?"
        )

        assert result["suggest"] is True
        assert "architecture" in result["keywords_matched"] or any(
            kw in result["keywords_matched"]
            for kw in ["critical", "trade-off", "migration"]
        )
        assert result["confidence"] >= 0.7

    def test_suggest_war_room_multi_option(self) -> None:
        """Multi-option plus other keywords triggers suggestion."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "We're facing a complex choice between microservices or "
            "monolith with significant architectural implications"
        )

        assert result["suggest"] is True
        assert "microservices or monolith" in result["keywords_matched"]

    def test_suggest_war_room_low_complexity(self) -> None:
        """Simple tasks don't trigger suggestion."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "Add a button to the homepage"
        )

        assert result["suggest"] is False
        assert result["confidence"] < 0.7

    def test_keyword_inside_another_word_does_not_count(self) -> None:
        """'vs' inside 'devs' is not a strategic keyword.

        The substring added 0.3 and flipped the
        verdict, 0.85 for "...for the devs" against 0.55 for "...for the team".
        """
        devs = WarRoomOrchestrator.should_suggest_war_room(
            "Refactor the complex parser for the devs"
        )
        team = WarRoomOrchestrator.should_suggest_war_room(
            "Refactor the complex parser for the team"
        )

        assert "vs" not in devs["keywords_matched"]
        assert devs["suggest"] is team["suggest"] is False
        assert devs["confidence"] == team["confidence"]

    def test_suggest_war_room_trade_off(self) -> None:
        """Trade-off with complexity triggers suggestion."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "There's a complex trade-off here that could be risky "
            "and requires considering multiple approaches"
        )

        assert result["suggest"] is True
        assert "trade-off" in result["keywords_matched"]

    def test_suggest_war_room_threshold_configurable(self) -> None:
        """Complexity threshold is configurable."""
        message = "Should we refactor this module?"

        default_result = WarRoomOrchestrator.should_suggest_war_room(message)
        low_result = WarRoomOrchestrator.should_suggest_war_room(
            message, complexity_threshold=0.2
        )
        high_result = WarRoomOrchestrator.should_suggest_war_room(
            message, complexity_threshold=0.95
        )

        assert low_result["confidence"] == default_result["confidence"]
        assert low_result["suggest"] is True
        assert high_result["suggest"] is False

    def test_reason_multi_option(self) -> None:
        """Multi-option messages produce 'Multiple approaches' reason."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "Should we use microservices or monolith architecture?"
        )
        assert result["suggest"] is True
        assert "Multiple approaches" in result["reason"]

    def test_reason_strategic(self) -> None:
        """Strategic messages without multi-option produce strategic reason."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "This is a critical architectural migration decision"
        )
        assert result["suggest"] is True
        assert "Strategic decision" in result["reason"]

    def test_reason_high_stakes(self) -> None:
        """High-stakes-only messages still trigger suggestion."""
        result = WarRoomOrchestrator.should_suggest_war_room(
            "This is a risky uncertain complicated task that is critical"
        )
        assert result["suggest"] is True


# -------------------------------------------------------------------
# Full convene() flow
# -------------------------------------------------------------------


class TestFullConveneFlow:
    """Test full convene() flow with all phases."""

    @pytest.mark.asyncio
    async def test_convene_completes_all_phases(
        self,
        orchestrator: WarRoomOrchestrator,
        convene_mocks: dict[str, AsyncMock],
    ) -> None:
        """convene() calls every phase and sets status to completed."""
        session = await orchestrator.convene(
            problem="Test full flow",
            context_files=["*.py"],
            mode="lightweight",
        )

        assert session.status == "completed"
        assert session.session_id.startswith("war-room-")
        for name in _CONVENE_PHASES:
            if name != "_should_escalate":
                convene_mocks[name].assert_called_once()

    @pytest.mark.asyncio
    async def test_convene_triggers_escalation(
        self,
        orchestrator: WarRoomOrchestrator,
        convene_mocks: dict[str, AsyncMock],
    ) -> None:
        """convene() escalates to full_council when _should_escalate is True."""
        convene_mocks["_should_escalate"].return_value = True
        # Add _escalate mock (not in the default fixture)
        with patch.object(
            orchestrator, "_escalate", new_callable=AsyncMock
        ) as mock_escalate:
            session = await orchestrator.convene(
                problem="Complex problem",
                mode="lightweight",
            )

        assert session.escalated is True
        assert session.mode == "full_council"
        mock_escalate.assert_called_once()

    @pytest.mark.asyncio
    async def test_convene_failure_persists_session(
        self,
        orchestrator: WarRoomOrchestrator,
    ) -> None:
        """convene() persists session even on failure."""
        with patch.object(
            orchestrator, "_phase_intel", new_callable=AsyncMock
        ) as mock_intel:
            mock_intel.side_effect = RuntimeError("Simulated failure")

            with pytest.raises(RuntimeError, match="Simulated failure"):
                await orchestrator.convene(problem="Failing test")

        sessions = orchestrator.list_sessions()
        assert len(sessions) == 1
        assert "failed" in sessions[0]["status"]

    @pytest.mark.asyncio
    async def test_convene_clears_availability_cache(
        self,
        orchestrator: WarRoomOrchestrator,
        convene_mocks: dict[str, AsyncMock],
    ) -> None:
        """convene() clears availability cache at start of session."""
        _expert_availability["test:model"] = True

        await orchestrator.convene("test problem")

        assert "test:model" not in _expert_availability

    @pytest.mark.asyncio
    async def test_convene_captures_fallback_notice(
        self,
        orchestrator: WarRoomOrchestrator,
        convene_mocks: dict[str, AsyncMock],
    ) -> None:
        """convene() captures fallback notices in session artifacts."""

        async def mock_intel_with_fallback(*_a, **_k):
            _haiku_fallback_notices.append("Test fallback notice")

        convene_mocks["_phase_intel"].side_effect = mock_intel_with_fallback

        session = await orchestrator.convene("test problem")

        assert "fallback_notice" in session.artifacts
        assert "Test fallback notice" in session.artifacts["fallback_notice"]


# -------------------------------------------------------------------
# Delphi convene flow
# -------------------------------------------------------------------


class TestDelphiConvene:
    """Test Delphi convene flow."""

    @pytest.mark.asyncio
    async def test_convene_delphi_full_flow(
        self,
        orchestrator: WarRoomOrchestrator,
        delphi_mocks: dict[str, AsyncMock],
    ) -> None:
        """Delphi convene iterates until convergence threshold is met."""
        # First call below threshold, second above
        delphi_mocks["_compute_convergence"].side_effect = [0.5, 0.9]

        session = await orchestrator.convene_delphi(
            problem="Delphi test",
            max_rounds=3,
            convergence_threshold=0.85,
        )

        assert session.status == "completed"
        assert session.metrics["delphi_mode"] is True
        assert session.metrics["final_convergence"] == 0.9

    @pytest.mark.asyncio
    async def test_convene_delphi_failure_persists(
        self,
        orchestrator: WarRoomOrchestrator,
    ) -> None:
        """Delphi convene persists session on failure."""
        with patch(
            "scripts.war_room.delphi.phase_intel",
            new_callable=AsyncMock,
        ) as mock_intel:
            mock_intel.side_effect = RuntimeError("Delphi failure")

            with pytest.raises(RuntimeError, match="Delphi failure"):
                await orchestrator.convene_delphi(
                    problem="Failing Delphi test",
                )

        sessions = orchestrator.list_sessions()
        assert len(sessions) == 1
        assert "failed" in sessions[0]["status"]
