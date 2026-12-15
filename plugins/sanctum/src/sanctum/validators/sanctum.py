"""Whole-plugin orchestrator validator (AR-06)."""

from __future__ import annotations

from pathlib import Path
from typing import Union

from ._results import (
    AgentValidationResult,
    CommandValidationResult,
    SanctumValidationReport,
    SkillValidationResult,
)
from .agent import AgentValidator
from .command import CommandValidator
from .plugin import PluginValidator
from .skill import SkillValidator

ComponentResult = Union[
    AgentValidationResult, SkillValidationResult, CommandValidationResult
]


def iter_component_files(path: Path) -> list[tuple[str, Path]]:
    """Return (kind, file) for every agent, skill and command, sorted."""
    path = Path(path)
    found: list[tuple[str, Path]] = []
    found.extend(("agent", f) for f in sorted((path / "agents").glob("*.md")))
    found.extend(
        ("skill", d / "SKILL.md")
        for d in sorted((path / "skills").glob("*"))
        if (d / "SKILL.md").is_file()
    )
    found.extend(("command", f) for f in sorted((path / "commands").glob("*.md")))
    return found


def validate_component(kind: str, component: Path) -> ComponentResult:
    """Validate one component file with the validator for its kind."""
    if kind == "agent":
        return AgentValidator.validate_file(component)
    if kind == "skill":
        return SkillValidator.validate_file(component)
    return CommandValidator.validate_file(component)


class SanctumValidator:
    """Detailed validator for the sanctum plugin."""

    @staticmethod
    def validate_plugin(path: Path) -> SanctumValidationReport:
        """Validate entire plugin structure."""
        path = Path(path)

        # Validate plugin structure
        plugin_result = PluginValidator.validate_plugin_dir(path)

        agent_results: list[AgentValidationResult] = []
        skill_results: list[SkillValidationResult] = []
        command_results: list[CommandValidationResult] = []

        for kind, component in iter_component_files(path):
            if kind == "agent":
                agent_results.append(AgentValidator.validate_file(component))
            elif kind == "skill":
                skill_results.append(SkillValidator.validate_file(component))
            else:
                command_results.append(CommandValidator.validate_file(component))

        # Calculate totals
        total_errors = len(plugin_result.errors)
        total_warnings = len(plugin_result.warnings)

        for agent_result in agent_results:
            total_errors += len(agent_result.errors)
            total_warnings += len(agent_result.warnings)

        for skill_result in skill_results:
            total_errors += len(skill_result.errors)
            total_warnings += len(skill_result.warnings)

        for command_result in command_results:
            total_errors += len(command_result.errors)
            total_warnings += len(command_result.warnings)

        is_valid = total_errors == 0

        return SanctumValidationReport(
            is_valid=is_valid,
            plugin_result=plugin_result,
            agent_results=agent_results,
            skill_results=skill_results,
            command_results=command_results,
            total_errors=total_errors,
            total_warnings=total_warnings,
        )
