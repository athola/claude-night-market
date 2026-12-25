"""Expert configurations and command resolution for War Room.

Contains EXPERT_CONFIGS, panel definitions, availability testing,
and CLI command resolution (GLM fallback, Haiku fallback).

Note: Uses asyncio.create_subprocess_exec (safe, no shell injection).
"""

from __future__ import annotations

import asyncio
import logging
import os
import shlex
import shutil
from pathlib import Path

from scripts.delegation_services import SERVICES
from scripts.delegation_verify import verify_service
from scripts.war_room.config import (
    CLAUDE_HAIKU,
    CLAUDE_OPUS,
    CLAUDE_SONNET,
    GEMINI_FLASH,
    GEMINI_PRO,
    GLM_53,
    MINIMAX_M3_1_FLASH,
    MINIMAX_M4,
    MUSE_SPARK,
    QWEN_CODER,
)
from scripts.war_room.models import ExpertConfig

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Expert Configuration
# ---------------------------------------------------------------------------


def _registry_argv(service: str, model: str) -> list[str]:
    """Build an expert's argv from the delegation registry.

    War Room spelled these again, so a CLI-contract fix in the registry
    never reached it. The prompt flag, when the provider has one, stays
    last; the orchestrator escapes the prompt that follows it.
    """
    spec = SERVICES[service]
    argv = [spec.command, *spec.subcommand]
    if spec.model_flag:
        argv += [spec.model_flag, model]
    if spec.prompt_flag:
        argv.append(spec.prompt_flag)
    return argv


EXPERT_CONFIGS: dict[str, ExpertConfig] = {
    "supreme_commander": ExpertConfig(
        role="Supreme Commander",
        service="native",
        model=CLAUDE_OPUS,
        description="Final decision authority and synthesis",
        phases=["synthesis"],
    ),
    "chief_strategist": ExpertConfig(
        role="Chief Strategist",
        service="native",
        model=CLAUDE_SONNET,
        description="Approach generation and trade-off analysis",
        phases=["assessment", "coa"],
    ),
    "intelligence_officer": ExpertConfig(
        role="Intelligence Officer",
        service="gemini",
        model=GEMINI_PRO,
        description="Deep context analysis with 1M+ token window",
        phases=["intel"],
        command=_registry_argv("gemini", GEMINI_PRO),
    ),
    "field_tactician": ExpertConfig(
        role="Field Tactician",
        service="glm",
        model=GLM_53,
        description="Implementation feasibility assessment",
        phases=["coa"],
    ),
    "scout": ExpertConfig(
        role="Scout",
        service="qwen",
        model=QWEN_CODER,
        description="Rapid reconnaissance and data gathering",
        phases=["intel"],
        command=_registry_argv("qwen", QWEN_CODER),
    ),
    "red_team": ExpertConfig(
        role="Red Team Commander",
        service="gemini",
        model=GEMINI_FLASH,
        description="Adversarial challenge and failure mode identification",
        phases=["red_team", "premortem"],
        command=_registry_argv("gemini", GEMINI_FLASH),
    ),
    "logistics_officer": ExpertConfig(
        role="Logistics Officer",
        service="qwen",
        model=QWEN_CODER,
        description="Resource estimation and dependency analysis",
        phases=["coa"],
        command=_registry_argv("qwen", QWEN_CODER),
    ),
    # ``mmx text chat --message`` is the official MiniMax CLI contract; the
    # orchestrator appends the prompt as the final argv element, so the
    # message flag has to be last.
    "operational_advisor": ExpertConfig(
        role="Operational Advisor",
        service="minimax",
        model=MINIMAX_M4,
        description="Operational trade-off analysis with a large context window",
        phases=["intel", "coa"],
        command=_registry_argv("minimax", MINIMAX_M4),
        optional=True,
    ),
    "skeptical_analyst": ExpertConfig(
        role="Skeptical Analyst",
        service="minimax",
        model=MINIMAX_M3_1_FLASH,
        description="Rapid second-opinion challenge of proposed courses of action",
        phases=["red_team"],
        command=_registry_argv("minimax", MINIMAX_M3_1_FLASH),
        optional=True,
    ),
    # ``muse exec <prompt>`` takes the prompt positionally: Meta documents no
    # prompt flag, so the command ends at the --model value and the
    # orchestrator's trailing prompt lands in the right slot. The model is
    # passed because Muse Code's own default is the older muse-spark-1.2.
    "systems_engineer": ExpertConfig(
        role="Systems Engineer",
        service="muse",
        model=MUSE_SPARK,
        description="Repository-scale implementation review across a large codebase",
        phases=["intel", "coa"],
        command=_registry_argv("muse", MUSE_SPARK),
        optional=True,
    ),
}

LIGHTWEIGHT_PANEL = ["supreme_commander", "chief_strategist", "red_team"]
FULL_COUNCIL = list(EXPERT_CONFIGS.keys())


def active_panel(panel: list[str]) -> list[str]:
    """Drop opt-in experts whose CLI is not installed.

    An expert that is configured but unreachable does not sit out: it votes
    through the Haiku fallback, so an uninstalled provider adds duplicate
    ballots to the Borda count. Gating keeps opt-in providers from changing
    a deliberation for users who never installed them. Established experts
    are unaffected. Their fallback behavior is unchanged.
    """
    active: list[str] = []
    for key in panel:
        expert = EXPERT_CONFIGS.get(key)
        if expert is None:
            continue
        if expert.optional and not _optional_expert_installed(expert):
            continue
        active.append(key)
    return active


def _optional_expert_installed(expert: ExpertConfig) -> bool:
    """Report whether an opt-in expert's CLI is on PATH."""
    if not expert.command:
        return True
    return shutil.which(expert.command[0]) is not None


# Track which experts have been tested and their availability
_expert_availability: dict[str, bool] = {}
# Why an unavailable expert is unavailable, so the fallback notice can
# tell a missing binary from a missing or refused key.
_expert_unavailable_reason: dict[str, str] = {}
_haiku_fallback_notices: list[str] = []


# ---------------------------------------------------------------------------
# Command Resolution
# ---------------------------------------------------------------------------


#: A command for the fallback seat when it should not be Claude Haiku. Split
#: like a shell command line; the prompt is appended as its last argument,
#: as with ``llm -m gpt-4o-mini`` or ``ollama run llama3.2``.
FALLBACK_CMD_ENV = "WAR_ROOM_FALLBACK_CMD"
#: The model id the audit record names for that command. Without it the
#: record holds the command itself.
FALLBACK_MODEL_ENV = "WAR_ROOM_FALLBACK_MODEL"


def _custom_fallback_argv() -> list[str] | None:
    """Return the ``WAR_ROOM_FALLBACK_CMD`` argv, or None when blank.

    Raises ``FileNotFoundError`` naming the variable when the value cannot be
    split into words or names a command not on PATH.
    """
    raw = os.environ.get(FALLBACK_CMD_ENV, "").strip()
    if not raw:
        return None
    try:
        argv = shlex.split(raw)
    except ValueError as exc:
        raise FileNotFoundError(f"{FALLBACK_CMD_ENV} cannot be parsed: {exc}") from exc
    if not shutil.which(argv[0]):
        raise FileNotFoundError(
            f"{argv[0]!r} from {FALLBACK_CMD_ENV} not found in PATH"
        )
    return argv


def fallback_model() -> str:
    """Name the model that answers for an unavailable expert."""
    command = os.environ.get(FALLBACK_CMD_ENV, "").strip()
    if command:
        return os.environ.get(FALLBACK_MODEL_ENV, "").strip() or command
    return CLAUDE_HAIKU


def fallback_label() -> str:
    """Name the fallback in a notice or failure note."""
    model = fallback_model()
    return "Haiku" if model == CLAUDE_HAIKU else model


def get_haiku_command() -> list[str]:
    """Get the command that answers for an unavailable expert.

    ``WAR_ROOM_FALLBACK_CMD`` names any model CLI for this, so the panel
    does not need Claude. Without it the fallback is Claude Haiku through
    the ``claude`` CLI. Raises ``FileNotFoundError`` when the chosen command
    cannot be used: a named command is never replaced by Haiku.
    """
    custom = _custom_fallback_argv()
    if custom is not None:
        return custom
    if shutil.which("claude"):
        return ["claude", "--model", CLAUDE_HAIKU, "-p"]
    raise FileNotFoundError(
        "Claude CLI not found in PATH; cannot use Haiku fallback. Set "
        f"{FALLBACK_CMD_ENV} to use another model."
    )


async def check_expert_availability(expert: ExpertConfig) -> bool:
    """Report whether an external expert can take work, without a model call.

    Results are cached to avoid repeated probes.
    """
    cache_key = f"{expert.service}:{expert.model}"

    # Check cache first
    if cache_key in _expert_availability:
        return _expert_availability[cache_key]

    # Native experts are always available
    if expert.service == "native":
        _expert_availability[cache_key] = True
        return True

    # No completion: a "respond with 'ok'" probe was billed per expert and
    # could not tell a missing binary from a rejected key. A registry
    # provider gets the registry's own checks (PATH, environment,
    # credentials, version probe); the GLM wrapper gets a PATH check.
    service = SERVICES.get(expert.service) if expert.command else None
    issues: list[str] = []
    try:
        if service is not None:
            available, issues = await asyncio.to_thread(verify_service, service)
        else:
            command = get_expert_command(expert)[0]
            available = shutil.which(command) is not None
            if not available:
                issues = [f"{command} not found on PATH"]
    except (OSError, RuntimeError, ValueError) as exc:
        # The billed probe these replaced also read a raising check as
        # "unavailable", so the panel falls back rather than failing.
        logger.warning("availability check for %s raised: %s", expert.role, exc)
        available = False
        issues = [str(exc)]
    _expert_availability[cache_key] = available
    if not available and issues:
        _expert_unavailable_reason[cache_key] = issues[0]
    return available


def unavailable_reason(expert: ExpertConfig) -> str | None:
    """Return the first recorded reason an expert failed its availability check."""
    return _expert_unavailable_reason.get(f"{expert.service}:{expert.model}")


def get_fallback_notice() -> str:
    """Get accumulated fallback notices for user display."""
    if not _haiku_fallback_notices:
        return ""
    notices = "\n".join(f"  - {n}" for n in _haiku_fallback_notices)
    return f"\n⚠️ External LLM Fallbacks:\n{notices}\n"


def clear_availability_cache() -> None:
    """Clear the expert availability cache (useful for testing)."""
    _expert_availability.clear()
    _expert_unavailable_reason.clear()
    _haiku_fallback_notices.clear()


def get_glm_command(*, skip_permissions: bool = False) -> list[str]:
    """Resolve the GLM invocation command with fallback.

    The model id comes from the ExpertConfig, not from here.

    ``--dangerously-skip-permissions`` is added only when a caller passes
    ``skip_permissions=True``. The war-room GLM expert does not: it is
    asked for an opinion through ``-p`` and uses no tools, so it has no
    permission to bypass.

    Priority:
    1. ccgd (alias) - if available in PATH
    2. claude-glm - explicit fallback
    3. ~/.local/bin/claude-glm - direct path fallback
    """
    flags = ["--dangerously-skip-permissions"] if skip_permissions else []

    if shutil.which("ccgd"):
        return ["ccgd", *flags, "-p"]

    if shutil.which("claude-glm"):
        return ["claude-glm", *flags, "-p"]

    local_bin = Path.home() / ".local" / "bin" / "claude-glm"
    if local_bin.exists():
        return [str(local_bin), *flags, "-p"]

    raise RuntimeError(
        "GLM not available. Install claude-glm or configure the ccgd alias.\n"
        "Add to ~/.bashrc: alias ccgd='claude-glm'"
    )


def get_expert_command(expert: ExpertConfig) -> list[str]:
    """Get the command to invoke an expert.

    The GLM command carries ``expert.model`` explicitly. The sealed audit
    record attributes the answer to that id through ``expert_model`` and
    the metadata hash, so the call must name the same model the record
    does.

    Statically configured experts already name the model in ``command``
    and are returned unchanged.
    """
    if expert.service == "glm":
        cmd = get_glm_command(skip_permissions=False)
        if expert.model and "--model" not in cmd:
            # Before the trailing -p, which claude reads as "print this".
            insert_at = cmd.index("-p") if "-p" in cmd else len(cmd)
            cmd[insert_at:insert_at] = ["--model", expert.model]
        return cmd
    if expert.command:
        return expert.command.copy()
    raise RuntimeError(f"No command configured for {expert.role}")
