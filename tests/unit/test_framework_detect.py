"""Tests for framework_detect.py: agentic framework auto-detection.

Feature: Detect which agentic framework is running

As a night-market user
I want automatic detection of my runtime environment
So that skills and tools adapt to the right framework.
"""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from framework_detect import detect_framework, probe_version


class TestFrameworkDetection:
    """
    Feature: Detect agentic framework from environment

    As a bootstrapper
    I want to identify Claude Code, OpenClaw, or NemoClaw
    So that I can adapt behavior to the active runtime.
    """

    @pytest.mark.unit
    def test_detects_claude_code_from_claudecode_marker(self) -> None:
        """
        Scenario: Running inside Claude Code
        Given CLAUDECODE=1, the marker Claude Code sets in subprocesses
        When I detect the framework
        Then it identifies Claude Code with an unknown version.
        """
        env = {"CLAUDECODE": "1", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "claude-code"
        assert info.version == "unknown"

    @pytest.mark.unit
    def test_claude_code_version_read_when_present(self) -> None:
        """
        Scenario: A version variable accompanies the marker
        Given CLAUDECODE=1 and CLAUDE_CODE_VERSION set
        When I detect the framework
        Then the version comes from CLAUDE_CODE_VERSION.
        """
        env = {
            "CLAUDECODE": "1",
            "CLAUDE_CODE_VERSION": "2.1.80",
            "HOME": "/home/user",
        }
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "claude-code"
        assert info.version == "2.1.80"

    @pytest.mark.unit
    def test_claude_code_version_alone_does_not_detect(self) -> None:
        """
        Scenario: Only CLAUDE_CODE_VERSION is set
        Given Claude Code never sets that variable itself
        When I detect the framework
        Then it is not taken as proof of Claude Code.
        """
        env = {"CLAUDE_CODE_VERSION": "2.1.80", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "unknown"

    @pytest.mark.unit
    def test_claudecode_other_than_one_does_not_detect(self) -> None:
        """
        Scenario: CLAUDECODE carries a value other than 1
        When I detect the framework
        Then it does not identify Claude Code.
        """
        env = {"CLAUDECODE": "0", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "unknown"

    @pytest.mark.unit
    def test_detects_openclaw(self) -> None:
        """
        Scenario: Running inside OpenClaw
        Given OPENCLAW_HOME is set
        When I detect the framework
        Then it identifies OpenClaw.
        """
        env = {"OPENCLAW_HOME": "/home/user/.openclaw", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "openclaw"

    @pytest.mark.unit
    def test_detects_nemoclaw(self) -> None:
        """
        Scenario: Running inside NemoClaw
        Given NEMOCLAW_SANDBOX is set
        When I detect the framework
        Then it identifies NemoClaw.
        """
        env = {"NEMOCLAW_SANDBOX": "1", "OPENCLAW_HOME": "/x", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "nemoclaw"

    @pytest.mark.unit
    def test_nemoclaw_takes_precedence_over_openclaw(self) -> None:
        """
        Scenario: Both NemoClaw and OpenClaw vars present
        Given NemoClaw runs on top of OpenClaw
        When both env vars are set
        Then NemoClaw is detected (more specific).
        """
        env = {
            "NEMOCLAW_SANDBOX": "1",
            "OPENCLAW_HOME": "/home/user/.openclaw",
            "HOME": "/home/user",
        }
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "nemoclaw"

    @pytest.mark.unit
    def test_detects_unknown(self) -> None:
        """
        Scenario: No known framework detected
        Given no framework environment variables
        When I detect the framework
        Then it returns unknown with MCP suggestion.
        """
        env = {"HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.name == "unknown"

    @pytest.mark.unit
    def test_framework_info_has_install_hint(self) -> None:
        """
        Scenario: Install hints for each framework
        Given a detected framework
        When I check install_hint
        Then it contains framework-specific instructions.
        """
        env = {"OPENCLAW_HOME": "/home/user/.openclaw", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert "openclaw" in info.install_hint.lower()

    @pytest.mark.unit
    def test_framework_info_has_capabilities(self) -> None:
        """
        Scenario: Capability flags per framework
        Given a Claude Code detection
        When I check capabilities
        Then it shows skills, agents, hooks, commands support.
        """
        env = {"CLAUDECODE": "1", "HOME": "/home/user"}
        with patch.dict("os.environ", env, clear=True):
            info = detect_framework()
        assert info.capabilities["skills"] is True
        assert info.capabilities["agents"] is True
        assert info.capabilities["hooks"] is True
        assert info.capabilities["commands"] is True


class TestCommonHarnesses:
    """
    Feature: name the harness and its version instead of "unknown"

    Each marker below is set by the harness in the shell subprocesses it
    spawns. Sources, read 2026-12-04:
    - Claude Code: code.claude.com/docs/en/env-vars (CLAUDE_CODE_CHILD_SESSION),
      changelog 2.1.120 (AI_AGENT)
    - Codex: openai/codex codex-rs/core/src/exec_env.rs (CODEX_VERSION)
    - OpenCode: packages/core/src/tool/plugin/shell.ts (OPENCODE=1)
    - Qwen Code: shellExecutionService.ts (QWEN_CODE=1)
    - Gemini CLI: shellExecutionService.ts (GEMINI_CLI=1)
    - Cursor: docs.grok.com/build/agents-window/agent/tools/terminal.md
      (CURSOR_AGENT), hooks.md (CURSOR_VERSION)
    """

    @staticmethod
    def _detect(env: dict[str, str]):
        with patch.dict("os.environ", {"HOME": "/home/user", **env}, clear=True):
            return detect_framework()

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("env", "name", "version"),
        [
            (
                {"CLAUDECODE": "1", "AI_AGENT": "claude-code_2-1-336_agent"},
                "claude-code",
                "2.1.336",
            ),
            (
                {
                    "CLAUDE_CODE_CHILD_SESSION": "1",
                    "CLAUDE_CODE_EXECPATH": "/u/.local/share/claude/versions/2.1.336",
                },
                "claude-code",
                "2.1.336",
            ),
            ({"CODEX_VERSION": "0.140.0", "CODEX_THREAD_ID": "t"}, "codex", "0.140.0"),
            ({"CODEX_THREAD_ID": "t"}, "codex", "unknown"),
            ({"OPENCODE": "1", "AGENT": "1"}, "opencode", "unknown"),
            ({"QWEN_CODE": "1"}, "qwen-code", "unknown"),
            ({"GEMINI_CLI": "1"}, "gemini-cli", "unknown"),
            ({"CURSOR_AGENT": "1"}, "cursor", "unknown"),
            ({"CURSOR_AGENT": "1", "CURSOR_VERSION": "3.2.1"}, "cursor", "3.2.1"),
            ({"CURSOR_INVOKED_AS": "agent"}, "cursor", "unknown"),
        ],
    )
    def test_names_the_harness_and_its_version(self, env, name, version) -> None:
        info = self._detect(env)
        assert (info.name, info.version) == (name, version)

    @pytest.mark.unit
    def test_claude_code_inside_a_cursor_terminal_is_claude_code(self) -> None:
        """The CURSOR_* variables come from the outer terminal.

        Claude Code's per-spawn CLAUDE_CODE_CHILD_SESSION marks the
        harness actually running the subprocess.
        """
        info = self._detect(
            {
                "CLAUDE_CODE_CHILD_SESSION": "1",
                "CLAUDECODE": "1",
                "CURSOR_INVOKED_AS": "agent",
                "CURSOR_AGENT_CHAT_ID": "x",
            }
        )
        assert info.name == "claude-code"

    @pytest.mark.unit
    def test_an_ai_agent_value_alone_names_the_harness(self) -> None:
        """AI_AGENT is the cross-vendor marker gh reads (cli/cli detect.go)."""
        info = self._detect({"AI_AGENT": "devin"})
        assert info.name == "devin"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("agent", "name", "version"),
        [
            ("devin@1", "devin", "1"),
            ("claude-code_2-1-336_agent", "claude-code", "2.1.336"),
            ("devin", "devin", "unknown"),
        ],
    )
    def test_an_ai_agent_value_carries_its_version(
        self, agent: str, name: str, version: str
    ) -> None:
        """gh's underscore form puts the version between underscores."""
        info = self._detect({"AI_AGENT": agent})
        assert (info.name, info.version) == (name, version)

    @pytest.mark.unit
    @pytest.mark.parametrize("agent", ["@1", "_x", "@", "_2-1-336_agent"])
    def test_an_ai_agent_value_with_no_name_is_unknown(self, agent: str) -> None:
        """A value that names no harness is no detection, not a nameless one."""
        info = self._detect({"AI_AGENT": agent})
        assert (info.name, info.version) == ("unknown", "n/a")

    @pytest.mark.unit
    def test_probe_reads_the_version_from_the_binary(self) -> None:
        """With no version in the environment, ask the harness binary."""
        with (
            patch("framework_detect.shutil.which", return_value="/bin/gemini"),
            patch(
                "framework_detect.subprocess.run",
                return_value=type(
                    "R", (), {"stdout": "gemini 0.31.2\n", "returncode": 0}
                )(),
            ),
        ):
            assert probe_version("gemini-cli") == "0.31.2"

    @pytest.mark.unit
    def test_probe_without_the_binary_stays_unknown(self) -> None:
        with patch("framework_detect.shutil.which", return_value=None):
            assert probe_version("gemini-cli") == "unknown"
