"""Shared fixtures and configuration for conservation plugin testing.

This module provides common test fixtures, mocks, and utilities for testing
the conservation plugin's skills, commands, and agents following TDD/BDD principles.
"""

from __future__ import annotations

import importlib.util
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

# Load plugins/conftest_shared.py by path rather than by putting plugins/ on
# sys.path. A plugins/ entry binds every plugin directory that lacks an
# __init__.py as a namespace package, shadowing the installed distribution
# of the same name; see plugins/sanctum/tests/test_leyline_not_shadowed.py
# for what that costs. Loading by path also keeps the imports at the top of
# the file, so no E402 suppression is needed.
_CONFTEST_SHARED = Path(__file__).resolve().parents[2] / "conftest_shared.py"
_spec = importlib.util.spec_from_file_location("conftest_shared", _CONFTEST_SHARED)
if _spec is None or _spec.loader is None:  # pragma: no cover - packaging error
    raise ImportError(f"cannot load shared fixtures from {_CONFTEST_SHARED}")
_conftest_shared = importlib.util.module_from_spec(_spec)
sys.modules.setdefault("conftest_shared", _conftest_shared)
_spec.loader.exec_module(_conftest_shared)

isolate_claude_home = _conftest_shared.isolate_claude_home
mock_claude_tools = _conftest_shared.mock_claude_tools
mock_todo_write = _conftest_shared.mock_todo_write
register_standard_markers = _conftest_shared.register_standard_markers
tag_items_by_keywords = _conftest_shared.tag_items_by_keywords
temp_skill_file = _conftest_shared.temp_skill_file

__all__ = [
    "isolate_claude_home",
    "mock_claude_tools",
    "mock_todo_write",
    "register_standard_markers",
    "tag_items_by_keywords",
    "temp_skill_file",
]

# Constants for PLR2004 magic values
FIVE = 5
SECONDS_PER_HOUR = 3600

# Constants for test thresholds and limits
CPU_USAGE_THRESHOLD = 80
TOKEN_USAGE_THRESHOLD = 10000
MECW_THRESHOLD = 0.5  # 50% rule
LOW_UTILIZATION_THRESHOLD = 0.3
OPTIMAL_UTILIZATION_THRESHOLD = 0.5
HIGH_UTILIZATION_THRESHOLD = 0.7


@pytest.fixture(autouse=True)
def _no_ambient_session_id(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear the session id of the Claude Code session running pytest.

    Claude Code exports CLAUDE_CODE_SESSION_ID to every Bash and hook
    subprocess, and the hooks read it before CLAUDE_SESSION_ID. Left in
    place, it decides which transcript a test resolves.
    """
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    # A relocated config dir outranks the CLAUDE_HOME the tests set.
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)


@pytest.fixture(autouse=True)
def _private_state_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """Give each test its own hook state directory.

    The band state the hooks keep would otherwise land in the shared
    per-user temp directory and carry one test's announced band into the
    next. A test that sets CONSERVE_STATE_DIR itself still wins.
    """
    monkeypatch.setenv("CONSERVE_STATE_DIR", str(tmp_path_factory.mktemp("state")))


@pytest.fixture
def conservation_plugin_root():
    """Return the conservation plugin root directory."""
    return Path(__file__).parent.parent


@pytest.fixture
def sample_skill_content() -> str:
    """Sample valid skill file content with frontmatter for conservation."""
    return """---
name: token-conservation-test
description: Test skill for token conservation workflow methodology
category: conservation
token_budget: 150
progressive_loading: true
dependencies:
  hub: []
  modules: []
tools:
  - Read
  - Glob
  - Grep
  - Bash
  - TodoWrite
tags:
  - conservation
  - tokens
  - optimization
---

# Token Conservation Test Skill

Test skill for validating token conservation workflow patterns.

## TodoWrite Items

- `token-conservation-test:quota-check`
- `token-conservation-test:context-plan`
- `token-conservation-test:delegation-check`
- `token-conservation-test:compression-review`
- `token-conservation-test:logging`

## Usage

Use this skill to test token conservation patterns.
"""


@pytest.fixture
def sample_context_optimization_skill() -> str:
    """Sample context optimization skill content."""
    return """---
name: context-optimization-test
description: Test skill for MECW principles and context optimization
category: conservation
token_budget: 200
progressive_loading: true
dependencies:
  hub: []
  modules: []
tools:
  - Read
  - Glob
  - Grep
  - Bash
  - TodoWrite
tags:
  - conservation
  - context
  - MECW
  - optimization
---

# Context Optimization Test Skill

Test skill for validating context optimization and MECW principles.

## TodoWrite Items

- `context-optimization-test:mecw-assessment`
- `context-optimization-test:context-classification`
- `context-optimization-test:module-coordination`
- `context-optimization-test:synthesis`
- `context-optimization-test:validation`

## Usage

Use this skill to test context optimization patterns.
"""


@pytest.fixture
def sample_plugin_json():
    """Sample valid conservation plugin.json configuration."""
    return {
        "name": "conservation",
        "version": "2.0.0",
        "description": (
            "Resource optimization and performance monitoring toolkit for "
            "efficient Claude Code workflows"
        ),
        "skills": [
            {
                "name": "context-optimization",
                "description": "Optimize context usage by implementing MECW principles",
                "file": "skills/context-optimization/SKILL.md",
            },
            {
                "name": "token-conservation",
                "description": "Minimize token usage through conservative prompting",
                "file": "skills/token-conservation/SKILL.md",
            },
            {
                "name": "mcp-code-execution",
                "description": "Optimize code execution using MCP patterns",
                "file": "skills/mcp-code-execution/SKILL.md",
            },
            {
                "name": "cpu-gpu-performance",
                "description": "Monitor CPU/GPU performance and resource usage",
                "file": "skills/cpu-gpu-performance/SKILL.md",
            },
        ],
        "commands": [
            {
                "name": "optimize-context",
                "description": "Optimize context usage and apply MECW principles",
                "usage": "/optimize-context [target]",
                "file": "commands/optimize-context.md",
            },
        ],
        "agents": [
            {
                "name": "context-optimizer",
                "description": "Autonomous agent for context optimization",
                "file": "agents/context-optimizer.md",
                "tools": ["Read", "Glob", "Grep", "Bash", "TodoWrite"],
            },
        ],
    }


@pytest.fixture
def sample_token_quota():
    """Sample token quota configuration."""
    return {
        "session_duration_hours": 2.5,
        "weekly_usage_tokens": 45000,
        "weekly_limit_tokens": 100000,
        "remaining_budget_tokens": 55000,
        "rolling_cap_hours": 5,
        "task_max_tokens": 5000,
    }


@pytest.fixture
def sample_context_analysis():
    """Sample context analysis results."""
    return {
        "total_context_tokens": 8500,
        "context_window_size": 1000000,
        "utilization_percentage": 4.25,
        "status": "LOW",
        "mecw_compliance": True,
        "risk_factors": [],
        "recommendations": [
            "Context usage is within optimal range",
            "Continue with current approach",
        ],
    }


@pytest.fixture
def sample_performance_metrics():
    """Sample performance monitoring metrics."""
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "cpu_usage_percent": 15.2,
        "memory_usage_mb": 512,
        "gpu_usage_percent": 0.0,
        "token_generation_rate": 45.5,
        "response_time_seconds": 1.2,
        "context_compression_ratio": 0.85,
        "tool_calls_per_minute": 3.2,
    }


# temp_skill_file, mock_todo_write, and mock_claude_tools
# are imported from conftest_shared


@pytest.fixture
def mock_performance_monitor():
    """Mock performance monitoring functionality."""

    class MockPerformanceMonitor:
        def __init__(self) -> None:
            self.metrics_history = []
            self.alerts = []

        def collect_metrics(self):
            return {
                "cpu_usage": 20.5,
                "memory_usage": 1024,
                "token_usage": 5000,
                "context_efficiency": 0.85,
            }

        def check_thresholds(self, metrics):
            alerts = []
            if metrics["cpu_usage"] > CPU_USAGE_THRESHOLD:
                alerts.append("High CPU usage detected")
            if metrics["token_usage"] > TOKEN_USAGE_THRESHOLD:
                alerts.append("High token usage detected")
            return alerts

        def generate_report(self):
            return {
                "average_cpu": 25.3,
                "peak_memory": 2048,
                "total_tokens": 50000,
                "efficiency_score": 0.88,
            }

    return MockPerformanceMonitor()


@pytest.fixture
def mock_mecw_analyzer():
    """Mock MECW (Maximum Effective Context Window) analyzer."""

    class MockMECWAnalyzer:
        def __init__(self) -> None:
            self.context_window = 1000000
            self.mecw_threshold = MECW_THRESHOLD  # 50% rule

        def analyze_context_usage(self, context_tokens):
            utilization = context_tokens / self.context_window
            return {
                "utilization_percentage": utilization * 100,
                "status": self._classify_status(utilization),
                "mecw_compliant": utilization <= self.mecw_threshold,
                "recommended_actions": self._get_recommendations(utilization),
            }

        def _classify_status(self, utilization) -> str:
            if utilization < LOW_UTILIZATION_THRESHOLD:
                return "LOW"
            if utilization < OPTIMAL_UTILIZATION_THRESHOLD:
                return "OPTIMAL"
            if utilization < HIGH_UTILIZATION_THRESHOLD:
                return "HIGH"
            return "CRITICAL"

        def _get_recommendations(self, utilization):
            if utilization < LOW_UTILIZATION_THRESHOLD:
                return ["Context usage is low, optimization not required"]
            if utilization < OPTIMAL_UTILIZATION_THRESHOLD:
                return ["Continue current approach, monitor usage"]
            if utilization < HIGH_UTILIZATION_THRESHOLD:
                return ["Consider context compression", "Evaluate token efficiency"]
            return [
                "Immediate context optimization required",
                "Use subagent delegation",
            ]

    return MockMECWAnalyzer()


@pytest.fixture
def mock_token_quota_tracker():
    """Mock token quota tracking functionality."""

    class MockTokenQuotaTracker:
        def __init__(self) -> None:
            self.session_start = datetime.now(timezone.utc)
            self.weekly_usage = 45000
            self.weekly_limit = 100000

        def check_quota(self):
            session_duration = (
                datetime.now(timezone.utc) - self.session_start
            ).total_seconds() / SECONDS_PER_HOUR
            remaining = self.weekly_limit - self.weekly_usage
            return {
                "session_duration_hours": session_duration,
                "weekly_usage": self.weekly_usage,
                "weekly_limit": self.weekly_limit,
                "remaining_budget": remaining,
                "within_limits": session_duration < FIVE and remaining > 0,
            }

        def track_usage(self, tokens_used):
            self.weekly_usage += tokens_used
            return self.check_quota()

    return MockTokenQuotaTracker()


# Pytest hooks delegated to shared implementation
def pytest_configure(config) -> None:
    """Configure custom pytest markers."""
    register_standard_markers(config)


def pytest_collection_modifyitems(config, items) -> None:
    """Add custom markers to items based on their content."""
    tag_items_by_keywords(items)


# Helper functions for test data generation
def create_mock_conservation_skill(
    name: str,
    category: str = "conservation",
) -> dict[str, Any]:
    """Create a mock conservation skill configuration."""
    return {
        "name": name,
        "description": f"Test skill for {name}",
        "file": f"skills/{name}/SKILL.md",
        "category": category,
        "token_budget": 200,
        "progressive_loading": True,
    }


def create_mock_token_log_entry(
    session_id: str,
    tokens_used: int,
    operation: str,
) -> dict[str, Any]:
    """Create a mock token usage log entry."""
    return {
        "session_id": session_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "tokens_used": tokens_used,
        "operation": operation,
        "efficiency_score": 0.85,
    }


def create_mock_performance_metric(
    metric_name: str,
    value: float,
    unit: str,
) -> dict[str, Any]:
    return {
        "name": metric_name,
        "value": value,
        "unit": unit,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "threshold_exceeded": False,
    }


def create_mock_context_analysis(
    context_tokens: int,
    window_size: int = 1000000,
) -> dict[str, Any]:
    """Create a mock context analysis result."""
    utilization = context_tokens / window_size
    return {
        "context_tokens": context_tokens,
        "window_size": window_size,
        "utilization_percentage": utilization * 100,
        "status": "OPTIMAL"
        if utilization < OPTIMAL_UTILIZATION_THRESHOLD
        else "HIGH"
        if utilization < HIGH_UTILIZATION_THRESHOLD
        else "CRITICAL",
        "mecw_compliant": utilization <= OPTIMAL_UTILIZATION_THRESHOLD,
    }


# =============================================================================
# Context Warning Hook Fixtures
# =============================================================================


def _load_context_warning_module(monkeypatch):
    """Load the context_warning module from hooks directory.

    The registration in ``sys.modules`` ends with the test, so a test file
    that imported ``context_warning`` keeps patching its own copy.
    """
    hooks_path = Path(__file__).resolve().parent.parent / "hooks"
    module_path = hooks_path / "context_warning.py"

    spec = importlib.util.spec_from_file_location("context_warning", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Failed to load context_warning module spec")
    context_warning = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, "context_warning", context_warning)
    spec.loader.exec_module(context_warning)
    return context_warning


@pytest.fixture
def context_warning_module(monkeypatch):
    """Import the context_warning module and return a dict of key components.

    Returns:
        Dictionary containing threshold constants, classes, and functions.

    """
    context_warning = _load_context_warning_module(monkeypatch)
    return {
        "WARNING_THRESHOLD": context_warning.WARNING_THRESHOLD,
        "CRITICAL_THRESHOLD": context_warning.CRITICAL_THRESHOLD,
        "EMERGENCY_THRESHOLD": context_warning.EMERGENCY_THRESHOLD,
        "ContextSeverity": context_warning.ContextSeverity,
        "ContextAlert": context_warning.ContextAlert,
        "assess_context_usage": context_warning.assess_context_usage,
    }


@pytest.fixture
def context_warning_full_module(monkeypatch):
    """Import the full context_warning module.

    Returns:
        The complete module object for tests that need direct access.

    """
    return _load_context_warning_module(monkeypatch)


@pytest.fixture
def context_warning_reloader():
    """Return a function that reloads the context_warning module.

    Use this fixture when testing environment variable effects that
    require a fresh module import.

    Returns:
        A function that reloads and returns the module.

    """
    hooks_path = Path(__file__).resolve().parent.parent / "hooks"
    module_path = hooks_path / "context_warning.py"

    def reload_module():
        # Use unique module name to force fresh import
        module_name = f"context_warning_{uuid.uuid4().hex[:8]}"
        spec = importlib.util.spec_from_file_location(module_name, module_path)
        if spec is None or spec.loader is None:
            raise RuntimeError("Failed to load context_warning module spec")
        context_warning = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = context_warning
        spec.loader.exec_module(context_warning)
        return context_warning

    return reload_module
