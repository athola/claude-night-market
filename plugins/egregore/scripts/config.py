"""Egregore configuration management.

Provides nested dataclass configuration for the egregore plugin,
with JSON serialization and deserialization.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


@dataclass
class OverseerConfig:
    """Configuration for the human overseer notification channel."""

    method: str = "github-repo-owner"
    email: str | None = None
    webhook_url: str | None = None
    webhook_format: str = "generic"


@dataclass
class AlertsConfig:
    """Configuration for which events trigger alerts."""

    on_crash: bool = True
    on_rate_limit: bool = True
    on_pipeline_failure: bool = True
    on_completion: bool = True
    on_watchdog_relaunch: bool = True


@dataclass
class PipelineConfig:
    """Configuration for the issue processing pipeline."""

    max_attempts_per_step: int = 3
    skip_brainstorm_for_issues: bool = True
    auto_merge: bool = False
    # Opt-in completion-integrity gate. Default False keeps the
    # historical posture: the loop runs indefinitely and autonomously.
    # When True, a quality verdict of "fix-required" is treated as a
    # step failure (it cannot advance to ship), and merge is held for
    # human review regardless of auto_merge. See the quality-gate skill.
    completion_integrity: bool = False


@dataclass
class BudgetConfig:
    """Configuration for token budget tracking."""

    window_type: str = "5h"
    cooldown_padding_minutes: int = 10


@dataclass
class AgentConfig:
    """Which agent CLI egregore starts, when it is not Claude Code.

    Each is an argv list; the prompt is appended as the last argument.
    Empty keeps the default: ``claude -p`` for the watchdog's relaunch and
    ``claude --print --json-schema`` for the babysitter. The environment
    variables ``EGREGORE_AGENT_CMD`` and ``EGREGORE_JUDGE_CMD`` win over
    these when set. A value that is not such a list raises ``ValueError``:
    the operator named another agent, so Claude must not stand in for it.
    """

    relaunch_command: list[str] = field(default_factory=list)
    judge_command: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        """Refuse a command that is not a list of strings."""
        for name in ("relaunch_command", "judge_command"):
            words = getattr(self, name)
            if (
                not isinstance(words, list)
                or not all(isinstance(word, str) for word in words)
                or words[:1] == [""]
            ):
                raise ValueError(f"agent.{name} is not a list of strings: {words!r}")


@dataclass
class EgregoreConfig:
    """Top-level egregore configuration."""

    overseer: OverseerConfig = field(default_factory=OverseerConfig)
    alerts: AlertsConfig = field(default_factory=AlertsConfig)
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    budget: BudgetConfig = field(default_factory=BudgetConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)


def save_config(cfg: EgregoreConfig, path: Path) -> None:
    """Serialize an EgregoreConfig to a JSON file.

    Args:
        cfg: The configuration to save.
        path: File path to write JSON to.

    """
    path.parent.mkdir(parents=True, exist_ok=True)
    data = asdict(cfg)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _filter_fields(cls: type, data: dict) -> dict:
    """Return only the keys from *data* that match fields on *cls*."""
    known = {f.name for f in fields(cls)}
    return {k: v for k, v in data.items() if k in known}


def _section(data: dict, name: str) -> dict:
    """Return one section of the file. A missing or null section is empty."""
    section = data.get(name)
    if section is None:
        return {}
    if not isinstance(section, dict):
        raise ValueError(f"{name} is not a JSON object: {section!r}")
    return section


def load_config(path: Path) -> EgregoreConfig:
    """Load an EgregoreConfig from a JSON file.

    If the file does not exist, returns a default configuration.

    Args:
        path: File path to read JSON from.

    Returns:
        An EgregoreConfig instance.

    Raises:
        ValueError: The file is not JSON, or a value cannot be used.

    """
    if not path.exists():
        return EgregoreConfig()

    data = json.loads(path.read_text())
    if not isinstance(data, dict):
        raise ValueError("the file does not hold a JSON object")
    # The watchdog reads null as unset, so it is here too.
    agent = {k: v for k, v in _section(data, "agent").items() if v is not None}
    return EgregoreConfig(
        overseer=OverseerConfig(
            **_filter_fields(OverseerConfig, _section(data, "overseer"))
        ),
        alerts=AlertsConfig(**_filter_fields(AlertsConfig, _section(data, "alerts"))),
        pipeline=PipelineConfig(
            **_filter_fields(PipelineConfig, _section(data, "pipeline"))
        ),
        budget=BudgetConfig(**_filter_fields(BudgetConfig, _section(data, "budget"))),
        agent=AgentConfig(**_filter_fields(AgentConfig, agent)),
    )
