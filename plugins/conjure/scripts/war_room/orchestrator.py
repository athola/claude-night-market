"""Main War Room orchestrator class.

Slim coordinator that delegates to phase, expert, persistence, and delphi modules.

Note: Uses asyncio.create_subprocess_exec (safe, no shell injection).
"""

from __future__ import annotations

import asyncio
import functools
import os
import subprocess  # nosec B404 - Used safely with create_subprocess_exec (no shell)
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from scripts.delegation_prompt import _prompt_argv
from scripts.delegation_services import (
    SERVICES,
    inherited_environment,
    refused_credential_output,
)
from scripts.war_room import experts as _experts_mod
from scripts.war_room.delphi import (
    compute_convergence,
    convene_delphi,
    delphi_revision_round,
)
from scripts.war_room.experts import (
    EXPERT_CONFIGS,
    _haiku_fallback_notices,
    clear_availability_cache,
    fallback_label,
    fallback_model,
    get_expert_command,
    get_fallback_notice,
    get_haiku_command,
    unavailable_reason,
)
from scripts.war_room.hooks import should_suggest_war_room as _should_suggest_war_room
from scripts.war_room.models import ExpertInfo, MerkleDAG, WarRoomSession
from scripts.war_room.persistence import (
    archive_session,
    list_sessions,
    load_session,
    persist_session,
)
from scripts.war_room.phases import (
    compute_borda_scores,
    escalate,
    phase_assessment,
    phase_coa_development,
    phase_intel,
    phase_premortem,
    phase_red_team,
    phase_synthesis,
    phase_voting,
    should_escalate,
)

# Written as 120.0 at two call sites and as the literal "120s" in four
# messages before this, so changing it meant editing six places.
_SUBPROCESS_TIMEOUT_SECONDS = 120.0


# Built once at import rather than on every attribute miss. Phase methods
# are reached through __getattr__ so the class stays thin; the cost is that
# a typo in a phase name is a runtime AttributeError, not a static error.
_ORCH_BOUND: dict[str, Any] = {
    "_phase_intel": phase_intel,
    "_phase_assessment": phase_assessment,
    "_phase_coa_development": phase_coa_development,
    "_phase_red_team": phase_red_team,
    "_phase_voting": phase_voting,
    "_phase_premortem": phase_premortem,
    "_phase_synthesis": phase_synthesis,
    "_escalate": escalate,
    "_delphi_revision_round": delphi_revision_round,
}
_PLAIN: dict[str, Any] = {
    "_should_escalate": should_escalate,
    "_compute_convergence": compute_convergence,
    "_compute_borda_scores": compute_borda_scores,
}


class ExpertFailureNote(str):
    """A bracketed note that an expert's provider failed, not an answer.

    Internal to the invocation path: ``_invoke_expert`` turns it into
    ``None`` plus an entry in ``session.artifacts["expert_failures"]``, so
    no caller can mistake it for an opinion.
    """


# Answers a native seat: given the seat's config and its prompt, returns the
# seat's reply. Native seats are the orchestrating session's own, so only the
# caller can answer them.
NativeResponder = Callable[[Any, str], Awaitable[str]]


class WarRoomOrchestrator:
    """Orchestrates multi-LLM deliberation sessions.

    Responsibilities:
    - Expert panel management
    - Phase sequencing
    - Parallel dispatch
    - Response aggregation
    - Merkle-DAG maintenance
    - Strategeion persistence
    """

    def __init__(
        self,
        strategeion_path: Path | None = None,
        native_responder: NativeResponder | None = None,
    ) -> None:
        """Initialize orchestrator with Strategeion storage path.

        Nothing is written here: persistence creates the directories it
        needs, so a caller that only consults experts leaves no trace.

        ``native_responder`` answers the native seats (Supreme Commander,
        Chief Strategist). Without one ``convene()`` raises ``ValueError``
        before it contacts any seat.
        """
        self.strategeion = strategeion_path or (
            Path.home() / ".claude" / "memory-palace" / "strategeion"
        )
        self.native_responder = native_responder

    async def convene(
        self,
        problem: str,
        context_files: list[str] | None = None,
        mode: str = "lightweight",
    ) -> WarRoomSession:
        """Convene a new War Room session.

        Args:
            problem: The problem/decision to deliberate
            context_files: Optional file globs for context
            mode: "lightweight" or "full_council"

        Returns:
            Completed WarRoomSession with decision

        """
        self._require_native_responder()
        # Clear availability cache for fresh session
        clear_availability_cache()

        session = self._initialize_session(problem, mode)
        session.metrics["start_time"] = datetime.now().isoformat()

        try:
            # Phase 1: Intelligence
            await self._phase_intel(session, context_files)

            # Phase 2: Assessment
            await self._phase_assessment(session)

            # Phase 3: COA Development
            await self._phase_coa_development(session)

            # Escalation check
            if mode == "lightweight" and await self._should_escalate(session):
                session.escalated = True
                session.mode = "full_council"
                await self._escalate(session, context_files)

            # Phase 4: Red Team
            await self._phase_red_team(session)

            # Phase 5: Voting
            await self._phase_voting(session)

            # Phase 6: Premortem
            await self._phase_premortem(session)

            # Phase 7: Synthesis
            await self._phase_synthesis(session)

            session.status = "completed"

        except Exception as e:
            session.status = f"failed: {e}"
            raise

        finally:
            self._finalize_session(session)

        return session

    def _finalize_session(self, session: WarRoomSession) -> None:
        """Stamp the end time, keep any fallback notice, and persist.

        Runs whether the session completed or failed, for both the
        standard and the Delphi flow.
        """
        session.metrics["end_time"] = datetime.now().isoformat()
        fallback_notice = get_fallback_notice()
        if fallback_notice:
            session.artifacts["fallback_notice"] = fallback_notice
        self._persist_session(session)

    def _require_native_responder(self) -> None:
        """Refuse a full panel run that cannot produce a decision.

        The Supreme Commander and the Chief Strategist are native seats.
        Without a responder neither answers, yet every phase would still
        pay for the external seats and the session would read as
        completed with no decision.
        """
        if self.native_responder is None:
            raise ValueError(
                "convene needs a native_responder to answer the native seats; "
                "to consult external seats alone, use `python3 -m "
                "scripts.war_room consult`"
            )

    def _initialize_session(self, problem: str, mode: str) -> WarRoomSession:
        """Create new session with unique ID."""
        # The suffix keeps two sessions started in the same second apart.
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        session_id = f"war-room-{stamp}-{uuid.uuid4().hex[:6]}"
        return WarRoomSession(
            session_id=session_id,
            problem_statement=problem,
            mode=mode,
            merkle_dag=MerkleDAG(session_id),
        )

    async def _invoke_expert(
        self,
        expert_key: str,
        prompt: str,
        session: WarRoomSession,
        phase: str,
    ) -> str | None:
        """Invoke a single expert and record contribution.

        For external LLMs (Gemini, Qwen, GLM), tests availability first.
        Falls back to Haiku if external LLM is unavailable. Returns None
        when the provider failed: a failure is not an opinion, so it is
        recorded in ``expert_failures`` and never in the DAG.
        """
        expert = EXPERT_CONFIGS[expert_key]
        actual_model = expert.model
        result: str

        if expert.service == "native":
            # The orchestrating session answers for native experts, and this
            # script cannot see which model that is: under Cursor, Codex or
            # a non-Claude model, recording expert.model would seal a false
            # attribution. The session may name itself in
            # WAR_ROOM_NATIVE_MODEL.
            actual_model = os.environ.get("WAR_ROOM_NATIVE_MODEL") or "native"
            if self.native_responder is None:
                result = ExpertFailureNote(
                    f"[{expert.role} unanswered: native seats need a native_responder]"
                )
            else:
                result = await self.native_responder(expert, prompt)
        elif await _experts_mod.check_expert_availability(expert):
            # External expert is available - invoke directly
            result = await self._invoke_external(expert, prompt)
        else:
            # Fall back to Claude Haiku, or to WAR_ROOM_FALLBACK_CMD's model.
            actual_model = fallback_model()
            reason = unavailable_reason(expert)
            because = f" ({reason})" if reason else ""
            notice = (
                f"{expert.role} ({expert.model}) unavailable{because}, "
                f"using {fallback_label()} as fallback"
            )
            if notice not in _haiku_fallback_notices:
                _haiku_fallback_notices.append(notice)
            result = await self._invoke_haiku_fallback(expert, prompt)

        # A provider's error note is not an expert's answer, and the DAG is
        # the sealed record of what experts said.
        if isinstance(result, ExpertFailureNote):
            failures = session.artifacts.setdefault("expert_failures", {})
            failures[f"{phase}:{expert_key}"] = str(result)
            return None

        # Record in Merkle-DAG
        session.merkle_dag.add_contribution(
            content=result,
            phase=phase,
            round_number=len(session.phases_completed) + 1,
            expert=ExpertInfo(role=expert.role, model=actual_model),
        )

        return result

    async def _run_subprocess(
        self,
        cmd: list[str],
        label: str,
        not_found: str,
        service: Any = None,
    ) -> str:
        """Run ``cmd`` and return its stdout, or a bracketed failure note.

        Both invocation paths share this: the same create_subprocess_exec
        call, the same timeout, the same returncode check and the same three
        failure modes. Only the wording differs, which is what ``label`` and
        ``not_found`` carry. A registry ``service`` adds its ``env_unset``
        and its refused-credential markers, which an exit code of 0 hides.
        """
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                # The prompt is in argv. A CLI such as llm also reads stdin
                # when it is not a terminal, and an open pipe never ends.
                stdin=asyncio.subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=inherited_environment(service) if service is not None else None,
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(),
                    timeout=_SUBPROCESS_TIMEOUT_SECONDS,
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                raise
            # One stray byte from an external CLI is not a failed answer.
            if proc.returncode != 0:
                # Wrappers such as claude-glm print their error on stdout,
                # which left the note reading "failed: " with no reason.
                detail = stderr.decode(errors="replace").strip() or stdout.decode(
                    errors="replace"
                )
                return ExpertFailureNote(f"[{label} failed: {detail.strip()[:500]}]")
            out = stdout.decode(errors="replace")
            err = stderr.decode(errors="replace")
            if service is not None and refused_credential_output(out, err, service):
                return ExpertFailureNote(
                    f"[{label} failed: credential refused: {(out + err)[:500]}]"
                )
            return out
        # Both names: they are distinct classes before Python 3.11.
        except (asyncio.TimeoutError, TimeoutError):
            return ExpertFailureNote(
                f"[{label} timed out after {_SUBPROCESS_TIMEOUT_SECONDS:.0f}s]"
            )
        except FileNotFoundError:
            return ExpertFailureNote(not_found)
        except Exception as e:
            return ExpertFailureNote(f"[{label} error: {e}]")

    async def _invoke_haiku_fallback(self, expert: Any, prompt: str) -> str:
        """Invoke the fallback model for an unavailable external expert.

        Prefixes prompt with role context to maintain expert perspective.
        """
        role_prefix = (
            f"You are acting as the {expert.role} in a strategic War Room.\n"
            f"Your expertise: {expert.description}\n\n"
        )
        full_prompt = role_prefix + prompt
        label = f"{expert.role} ({fallback_label()} fallback)"

        try:
            cmd = get_haiku_command()
        except FileNotFoundError as e:
            return ExpertFailureNote(f"[{label} error: {e}]")
        cmd.append(full_prompt)
        return await self._run_subprocess(
            cmd,
            label,
            f"[{label} failed: CLI not found]",
        )

    async def _invoke_external(self, expert: Any, prompt: str) -> str:
        """Invoke external expert via CLI.

        Uses asyncio.create_subprocess_exec (safe, no shell injection).
        Arguments passed as list, not through shell.
        """
        cmd = get_expert_command(expert)
        # The GLM wrapper has no registry argv, but its env_unset and
        # refusal markers still apply: it sends to Z.ai, and an inherited
        # ANTHROPIC_API_KEY would go with it.
        registry = SERVICES.get(expert.service)
        service = registry if expert.command else None
        if service is None:
            # The GLM wrapper is `claude ... -p`, where -p is a switch and
            # the prompt is positional: a raw "-v" printed a version string
            # and exited 0, which read as an answer. The registry's glm
            # entry has no prompt flag, so its escaping puts "-v" after --.
            cmd.extend(_prompt_argv(registry, prompt) if registry else [prompt])
        else:
            # The registry's escaping, so a prompt starting with "-" is not
            # read as a CLI flag: it needs `--prompt=<text>` or `-- <text>`.
            if service.prompt_flag and cmd[-1] == service.prompt_flag:
                cmd.pop()
            cmd.extend(_prompt_argv(service, prompt))
        return await self._run_subprocess(
            cmd,
            expert.role,
            f"[{expert.role} command not found: {cmd[0]}]",
            registry,
        )

    async def _invoke_parallel(
        self,
        expert_keys: list[str],
        prompts: dict[str, str],
        session: WarRoomSession,
        phase: str,
    ) -> dict[str, str]:
        """Invoke multiple experts in parallel, keeping only real answers."""
        tasks = {
            key: self._invoke_expert(
                key, prompts.get(key, prompts.get("default", "")), session, phase
            )
            for key in expert_keys
            if key in EXPERT_CONFIGS
        }

        results = await asyncio.gather(*tasks.values(), return_exceptions=True)

        # A failure is not an opinion: kept out of what the phases and the
        # Borda count read. _invoke_expert has recorded a provider failure
        # already (None); an exception is recorded here.
        output: dict[str, str] = {}
        for key, result in zip(tasks.keys(), results):
            if isinstance(result, BaseException):
                failures = session.artifacts.setdefault("expert_failures", {})
                failures[f"{phase}:{key}"] = f"[Error: {result}]"
            elif result is not None:
                output[key] = str(result)
        return output

    def __getattr__(self, name: str) -> Any:
        """Delegate phase and utility method lookups to module-level functions."""
        if name in _ORCH_BOUND:
            return functools.partial(_ORCH_BOUND[name], self)
        if name in _PLAIN:
            return _PLAIN[name]
        raise AttributeError(
            f"{type(self).__name__!r} object has no attribute {name!r}"
        )

    # --- Persistence delegations ---

    def _persist_session(self, session: WarRoomSession) -> None:
        """Save session to Strategeion."""
        persist_session(self.strategeion, session)

    def load_session(self, session_id: str) -> WarRoomSession | None:
        """Load session from Strategeion."""
        return load_session(self.strategeion, session_id)

    def archive_session(
        self, session_id: str, project: str | None = None
    ) -> Path | None:
        """Archive completed session."""
        return archive_session(self.strategeion, session_id, project)

    def list_sessions(self, include_archived: bool = False) -> list[dict[str, Any]]:
        """List all War Room sessions."""
        return list_sessions(self.strategeion, include_archived)

    # --- Delphi mode delegation ---

    async def convene_delphi(
        self,
        problem: str,
        context_files: list[str] | None = None,
        max_rounds: int = 5,
        convergence_threshold: float = 0.85,
    ) -> WarRoomSession:
        """Convene Delphi-style War Room with iterative convergence.

        Delegates to delphi.convene_delphi to avoid code duplication.

        Args:
            problem: The problem/decision to deliberate
            context_files: Optional file globs for context
            max_rounds: Maximum Delphi rounds (default 5)
            convergence_threshold: Agreement threshold to stop (default 0.85)

        Returns:
            Completed WarRoomSession with Delphi convergence data

        """
        return await convene_delphi(
            self, problem, context_files, max_rounds, convergence_threshold
        )

    # --- Hook delegation ---

    @staticmethod
    def should_suggest_war_room(
        user_message: str,
        complexity_threshold: float = 0.7,
    ) -> dict[str, Any]:
        """Determine if War Room should be suggested based on message analysis."""
        return _should_suggest_war_room(user_message, complexity_threshold)
