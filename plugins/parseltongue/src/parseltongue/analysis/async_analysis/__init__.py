"""Async code analysis skill for parseltongue.

Provides detailed analysis of async Python code including:
- Async function detection and analysis
- Context manager pattern recognition
- Concurrency pattern detection
- Blocking call detection
- Missing await detection
- Error handling analysis
- Timeout pattern analysis
- Resource management analysis
- Performance analysis
- Race condition detection
- Event loop usage analysis
- Best practices validation
- Testing pattern analysis
- Complex scenario analysis
- Improvement suggestions
"""

from __future__ import annotations

from ._base import is_call_to, parse_code
from .blocking_detection import detect_blocking_calls, detect_missing_await
from .complex_scenarios import analyze_complex_scenarios, suggest_improvements
from .error_timeout import analyze_error_handling, analyze_timeouts
from .function_analysis import (
    analyze_async_functions,
    analyze_concurrency_patterns,
    analyze_context_managers,
)
from .race_conditions import detect_race_conditions
from .resource_performance import analyze_performance, analyze_resource_management
from .testing_eventloop import (
    analyze_event_loop_usage,
    analyze_testing_patterns,
    validate_best_practices,
)

__all__ = [
    "analyze_async_functions",
    "analyze_complex_scenarios",
    "analyze_concurrency_patterns",
    "analyze_context_managers",
    "analyze_error_handling",
    "analyze_event_loop_usage",
    "analyze_performance",
    "analyze_resource_management",
    "analyze_testing_patterns",
    "analyze_timeouts",
    "detect_blocking_calls",
    "detect_missing_await",
    "detect_race_conditions",
    "is_call_to",
    "parse_code",
    "suggest_improvements",
    "validate_best_practices",
]
