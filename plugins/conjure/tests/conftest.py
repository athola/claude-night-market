"""Pytest configuration and shared fixtures for conjure tests."""

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest


@pytest.fixture(autouse=True)
def _test_cli_binaries_are_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """verify_service checks PATH first; the fake CLIs here are not on it.

    Tests about a missing binary override this per test.
    """
    for name in ("delegation_verify", "scripts.delegation_verify"):
        module = sys.modules.get(name)
        if module is not None:
            monkeypatch.setattr(module, "_binary_on_path", lambda _command: True)


@pytest.fixture(autouse=True)
def _delegation_policy_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a developer's own opt-out out of the test run.

    Delegation reads CONJURE_DELEGATION from the environment, so whoever
    exported it to decline delegation for their own work would otherwise
    watch the chain tests fail on a machine where nothing is wrong.
    """
    monkeypatch.delenv("CONJURE_DELEGATION", raising=False)


@pytest.fixture(autouse=True)
def _war_room_settings_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a developer's own fallback command and model names out of the run.

    With ``WAR_ROOM_FALLBACK_CMD`` exported, a fallback test would start
    that command.
    """
    for name in list(os.environ):
        if name.startswith("WAR_ROOM_"):
            monkeypatch.delenv(name)


@pytest.fixture(autouse=True)
def _isolated_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Point HOME at a temp directory for every test.

    The quota tracker and usage logger default to files under
    ``~/.claude/hooks``. Without this, a test read the developer's real
    usage and wrote its own entries into it.
    """
    # Its own directory, not under tmp_path, so tests that list tmp_path
    # see only what they wrote.
    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    return home


@pytest.fixture
def temp_config_dir(tmp_path: Path) -> Path:
    """Create a temporary configuration directory."""
    config_dir = tmp_path / ".claude" / "hooks" / "delegation"
    config_dir.mkdir(parents=True)
    return config_dir


@pytest.fixture
def sample_config_file(temp_config_dir: Path) -> Path:
    """Create a sample configuration file."""
    config_file = temp_config_dir / "config.json"
    sample_config = {
        "services": {
            "custom_service": {
                "name": "custom_service",
                "command": "custom",
                "auth_method": "api_key",
                "auth_env_var": "CUSTOM_API_KEY",
                "quota_limits": {
                    "requests_per_minute": 30,
                    "requests_per_day": 500,
                    "tokens_per_day": 500000,
                },
            },
        },
    }
    config_file.write_text(json.dumps(sample_config, indent=2))
    return config_file


@pytest.fixture
def sample_usage_log(temp_config_dir: Path) -> Path:
    """Create a sample usage log file."""
    usage_log = temp_config_dir / "usage.jsonl"
    recent = (datetime.now() - timedelta(days=1)).isoformat()
    sample_entries = [
        {
            "timestamp": recent,
            "service": "gemini",
            "command": "gemini -p test prompt",
            "success": True,
            "duration": 2.5,
            "tokens_used": 100,
            "exit_code": 0,
            "error": None,
        },
        {
            "timestamp": recent,
            "service": "qwen",
            "command": "qwen -p another test",
            "success": False,
            "duration": 1.2,
            "tokens_used": 50,
            "exit_code": 1,
            "error": "Authentication failed",
        },
    ]

    with open(usage_log, "w") as f:
        f.writelines(json.dumps(entry) + "\n" for entry in sample_entries)

    return usage_log


@pytest.fixture
def sample_files(tmp_path: Path) -> list[Path]:
    """Create sample files for testing."""
    files = []

    # Python file
    py_file = tmp_path / "test.py"
    py_file.write_text("def hello():\n    print('Hello, World!')\n")
    files.append(py_file)

    # Markdown file
    md_file = tmp_path / "test.md"
    md_file.write_text("# Test Document\n\nThis is a test markdown file.")
    files.append(md_file)

    # JSON file
    json_file = tmp_path / "test.json"
    json_file.write_text('{"name": "test", "value": 123}')
    files.append(json_file)

    return files


@pytest.fixture
def mock_subprocess_run():
    """Mock subprocess.run for testing."""
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "Test output"
    mock_result.stderr = ""
    return mock_result


@pytest.fixture
def mock_tiktoken_encoder():
    """Mock tiktoken encoder for testing."""
    mock_encoder = MagicMock()
    mock_encoder.encode.return_value = list(range(100))  # Mock 100 tokens
    return mock_encoder


@pytest.fixture
def delegation_service_config():
    """Sample service configuration for testing."""
    return {
        "name": "test_service",
        "command": "test",
        "auth_method": "api_key",
        "auth_env_var": "TEST_API_KEY",
        "quota_limits": {
            "requests_per_minute": 60,
            "requests_per_day": 1000,
            "tokens_per_day": 1000000,
        },
    }


@pytest.fixture
def gemini_hook_script_content() -> str:
    """Content for gemini bridge hook script."""
    return """#!/bin/bash
# Gemini bridge hook script

echo "Gemini bridge hook executed"
echo "Arguments: $@"
"""


@pytest.fixture
def sample_skill_content() -> str:
    """Sample skill file content for testing."""
    return """---
name: gemini-delegation
description: Delegate tasks to Gemini models
category: delegation
tags: [gemini, delegation, llm]
dependencies: []
author: conjure-plugin
version: 1.0.0
---

# Gemini Delegation

## Overview

This skill enables delegation of tasks to Google's Gemini models.

## Usage

Use this skill when you need to:
- Delegate complex reasoning tasks
- Generate code with Gemini
- Process large documents

## Examples

```bash
conjure gemini "Explain this code" --files src/
```


## Implementation Guide

`★ Insight ─────────────────────────────────────`
The conjure plugin follows a **unified delegation pattern** where multiple LLM
services (Gemini, Qwen) are abstracted behind a common interface. This design enables:
- **Service polymorphism**: Easy addition of new LLM providers
- **Consistent error handling**: Unified approach to timeouts and failures
- **Cross-service logging**: Centralized usage tracking and quota management
`─────────────────────────────────────────────────`

The test structure follows **behavior-driven development** principles:
- **Given/When/Then** pattern for readable test scenarios
- **Test doubles** (mocks, fixtures) for isolated unit testing
- **Integration tests** that verify end-to-end workflows
- **Edge case coverage** for timeout, authentication, and quota scenarios
"""
