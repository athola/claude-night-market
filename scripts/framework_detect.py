#!/usr/bin/env python3
"""Detect which agentic framework is running and report capabilities.

Checks environment variables to identify Claude Code, Cursor, Codex,
Gemini CLI, Qwen Code, OpenCode, OpenClaw, NemoClaw, any harness that
sets ``AI_AGENT``, or a generic MCP environment.
Used by the night-market bootstrapper to adapt installation
and behavior guidance.

Usage:
    python scripts/framework_detect.py
    python scripts/framework_detect.py --json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import PurePath


@dataclass
class FrameworkInfo:
    """Detected framework information."""

    name: str
    version: str = "unknown"
    install_hint: str = ""
    capabilities: dict[str, bool] = field(default_factory=dict)

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "version": self.version,
            "install_hint": self.install_hint,
            "capabilities": self.capabilities,
        }


# Capability templates per framework
_CAPABILITIES = {
    "claude-code": {
        "skills": True,
        "agents": True,
        "hooks": True,
        "commands": True,
        "mcp": True,
        "a2a": False,
    },
    "openclaw": {
        "skills": True,
        "agents": False,
        "hooks": False,
        "commands": False,
        "mcp": True,
        "a2a": False,
    },
    "nemoclaw": {
        "skills": True,
        "agents": False,
        "hooks": False,
        "commands": False,
        "mcp": True,
        "a2a": False,
    },
    # Cursor imports Claude Code plugins' skills and hooks when Third-Party
    # Imports is on (docs.grok.com/build/agents-window/reference/
    # third-party-hooks.md).
    "cursor": {
        "skills": True,
        "agents": False,
        "hooks": True,
        "commands": False,
        "mcp": True,
        "a2a": False,
    },
    # Gemini CLI and Qwen Code run command hooks (gemini-cli
    # packages/core/src/hooks/hookRunner.ts; qwen-code docs hooks.md).
    "gemini-cli": {
        "skills": False,
        "agents": False,
        "hooks": True,
        "commands": False,
        "mcp": True,
        "a2a": False,
    },
    "qwen-code": {
        "skills": False,
        "agents": False,
        "hooks": True,
        "commands": False,
        "mcp": True,
        "a2a": False,
    },
    "unknown": {
        "skills": False,
        "agents": False,
        "hooks": False,
        "commands": False,
        "mcp": True,
        "a2a": True,
    },
}

_INSTALL_HINTS = {
    "claude-code": (
        "Add the marketplace: claude plugin marketplace add athola/night-market-flow\n"
        "Then install a plugin: claude plugin install sanctum@night-market-flow"
    ),
    "openclaw": (
        "Install from ClawHub: openclaw skills install night-market\n"
        "Or add the bridge plugin: "
        "openclaw plugin add bridge/openclaw/"
    ),
    "nemoclaw": (
        "Install from ClawHub (NemoClaw-compatible): "
        "openclaw skills install night-market\n"
        "Skills run within OpenShell sandbox automatically."
    ),
    "unknown": (
        "Use the MCP server for universal tool access, "
        "or A2A agent cards for agent discovery.\n"
        "MCP config: bridge/mcp/.mcp.json\n"
        "A2A cards: bridge/a2a/agent-cards.json"
    ),
}


# Binaries to ask for a version when the environment carries none.
_VERSION_COMMANDS = {
    "claude-code": ("claude", "--version"),
    "codex": ("codex", "--version"),
    "cursor": ("cursor-agent", "--version"),
    "gemini-cli": ("gemini", "--version"),
    "opencode": ("opencode", "--version"),
    "qwen-code": ("qwen", "--version"),
}
_VERSION_RE = re.compile(r"\d+\.\d+(?:\.\d+)?")


def _info(name: str, version: str) -> FrameworkInfo:
    """Build the record, with the generic hint for harnesses we lack one for."""
    return FrameworkInfo(
        name=name,
        version=version,
        install_hint=_INSTALL_HINTS.get(name, _INSTALL_HINTS["unknown"]),
        capabilities=_CAPABILITIES.get(name, _CAPABILITIES["unknown"]),
    )


def _claude_code_version() -> str:
    """Read the version Claude Code leaves in its subprocess environment.

    ``AI_AGENT`` (changelog 2.1.120) is ``claude-code_2-1-336_agent``, with
    dashes because gh accepts only ``[a-zA-Z0-9_-]``. The install path in
    ``CLAUDE_CODE_EXECPATH`` ends in the version directory.
    """
    agent = os.environ.get("AI_AGENT", "")
    match = re.fullmatch(r"claude-code_(\d+(?:-\d+)+)(?:_.*)?", agent)
    if match:
        return match.group(1).replace("-", ".")
    tail = PurePath(os.environ.get("CLAUDE_CODE_EXECPATH", "")).name
    if _VERSION_RE.fullmatch(tail):
        return tail
    return os.environ.get("CLAUDE_CODE_VERSION", "unknown")


def probe_version(name: str) -> str:
    """Ask the harness binary for its version, or return ``unknown``.

    Kept out of :func:`detect_framework` so detection stays a pure read of
    the environment. The binary found on PATH may not be the one running.
    """
    command = _VERSION_COMMANDS.get(name)
    if command is None or shutil.which(command[0]) is None:
        return "unknown"
    try:
        completed = subprocess.run(
            list(command), capture_output=True, text=True, timeout=5, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    match = _VERSION_RE.search(completed.stdout or "")
    return match.group(0) if match else "unknown"


def detect_framework() -> FrameworkInfo:
    """Detect the active agentic framework from environment."""
    # NemoClaw check first (runs on top of OpenClaw)
    if os.environ.get("NEMOCLAW_SANDBOX"):
        return FrameworkInfo(
            name="nemoclaw",
            version=os.environ.get("NEMOCLAW_VERSION", "unknown"),
            install_hint=_INSTALL_HINTS["nemoclaw"],
            capabilities=_CAPABILITIES["nemoclaw"],
        )

    env = os.environ
    # Every marker is inherited, so the innermost harness is the one whose
    # per-spawn marker is checked first. CLAUDE_CODE_CHILD_SESSION is set
    # only by Claude Code's own tools and hooks (env-vars docs), so Claude
    # Code run from a Cursor terminal is still Claude Code.
    if env.get("CLAUDE_CODE_CHILD_SESSION") == "1":
        return _info("claude-code", _claude_code_version())
    # openai/codex codex-rs/core/src/exec_env.rs injects CODEX_VERSION.
    if env.get("CODEX_VERSION") or env.get("CODEX_THREAD_ID"):
        return _info("codex", env.get("CODEX_VERSION") or "unknown")
    # anomalyco/opencode packages/core/src/tool/plugin/shell.ts
    if env.get("OPENCODE") == "1":
        return _info("opencode", "unknown")
    # Qwen Code is a Gemini CLI fork, so it is checked first.
    if env.get("QWEN_CODE") == "1":
        return _info("qwen-code", "unknown")
    if env.get("GEMINI_CLI") == "1":
        return _info("gemini-cli", "unknown")
    # CURSOR_AGENT is the documented agent-shell check (docs.grok.com
    # agent/tools/terminal.md). The other two were observed in a Cursor
    # agent shell on 2026-12-03. CURSOR_VERSION is set for hooks only.
    if (
        env.get("CURSOR_AGENT")
        or env.get("CURSOR_AGENT_CHAT_ID")
        or env.get("CURSOR_INVOKED_AS") == "agent"
    ):
        return _info("cursor", env.get("CURSOR_VERSION") or "unknown")
    # Claude Code sets CLAUDECODE=1 in Bash and hook subprocesses, and IDE
    # extensions set it in their terminals too. It is checked before
    # OPENCLAW_HOME, a config path a user may export globally.
    if env.get("CLAUDECODE") == "1":
        return _info("claude-code", _claude_code_version())

    # OpenClaw
    if os.environ.get("OPENCLAW_HOME"):
        return FrameworkInfo(
            name="openclaw",
            version=os.environ.get("OPENCLAW_VERSION", "unknown"),
            install_hint=_INSTALL_HINTS["openclaw"],
            capabilities=_CAPABILITIES["openclaw"],
        )

    # AI_AGENT is the cross-vendor marker gh reads first (cli/cli
    # internal/agents/detect.go). Forms seen: "devin", "devin@1",
    # "claude-code_2-1-336_agent".
    agent = env.get("AI_AGENT", "").strip()
    name, _, version = agent.partition("@")
    name, _, rest = name.partition("_")
    # A value with nothing before its "@" or "_" names no harness.
    if name:
        underscored = re.match(r"(\d+(?:-\d+)*)(?:_|$)", rest)
        if not version and underscored:
            version = underscored.group(1).replace("-", ".")
        return _info(name, version or "unknown")

    # Unknown / generic MCP
    return FrameworkInfo(
        name="unknown",
        version="n/a",
        install_hint=_INSTALL_HINTS["unknown"],
        capabilities=_CAPABILITIES["unknown"],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Detect active agentic framework")
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output as JSON",
    )
    args = parser.parse_args()

    info = detect_framework()
    if info.version == "unknown":
        info.version = probe_version(info.name)

    if args.json:
        print(json.dumps(info.to_dict(), indent=2))
        return

    print(f"Framework: {info.name}")
    print(f"Version:   {info.version}")
    print()
    print("Capabilities:")
    for cap, supported in info.capabilities.items():
        marker = "+" if supported else "-"
        print(f"  [{marker}] {cap}")
    print()
    print("Install:")
    for line in info.install_hint.split("\n"):
        print(f"  {line}")


if __name__ == "__main__":
    main()
