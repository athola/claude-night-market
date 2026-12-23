#!/usr/bin/env python3
"""TDD/BDD Gate: Enforce test-first development before implementation.

This hook implements the Iron Law: NO IMPLEMENTATION WITHOUT A FAILING TEST FIRST

It fires on PreToolUse for Write/Edit/MultiEdit operations and checks:
1. Is this an implementation file (skill, module, Python code)?
2. Does a corresponding test file exist?
3. If not, inject a reminder to write tests first

This prevents "Cargo Cult TDD" where tests are written after implementation
to validate pre-conceived solutions rather than drive design.

BDD (Behavior-Driven Development) is enforced alongside TDD:
- Tests should describe behavior in Given/When/Then format
- Test classes should have Feature docstrings
- Test methods should have Scenario docstrings
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# File type classification
# Only executable code types are gated. Markdown modules/commands are agent
# instructions, and abstract:skills-eval validates them.
SKILL_FILE = "skill"
PYTHON_FILE = "python"


def _find_plugin_root(path: Path) -> Path | None:
    """Find the plugin root by looking for pyproject.toml or .claude-plugin.

    Returns None if no plugin root is found (prevents traversal to filesystem root).
    """
    plugin_root = path.parent
    while plugin_root != plugin_root.parent:
        has_pyproject = (plugin_root / "pyproject.toml").exists()
        has_plugin = (plugin_root / ".claude-plugin").exists()
        if has_pyproject or has_plugin:
            return plugin_root
        plugin_root = plugin_root.parent
    return None


def _check_python_file(path: Path) -> tuple[bool, str | None]:
    """Check if a Python file is an implementation file."""
    # Exclude test files
    if path.name.startswith("test_") or path.name.endswith("_test.py"):
        return False, None
    # Exclude conftest and __init__
    if path.name in ("conftest.py", "__init__.py"):
        return False, None
    # Exclude files in tests directory
    if "tests" in path.parts:
        return False, None
    return True, PYTHON_FILE


def is_implementation_file(file_path: str) -> tuple[bool, str | None]:
    """Check if the file is an implementation file that requires tests.

    Markdown files (.md) in modules/ and commands/ directories are excluded
    because they are agent instruction documents, not executable code testable
    by pytest. Use abstract:skills-eval or abstract:test-skill for those.
    SKILL.md files are still gated as they define core skill behavior.
    """
    path = Path(file_path)

    # Skill files (SKILL.md defines core behavior: keep gated)
    if path.name == "SKILL.md":
        return True, SKILL_FILE

    # Python implementation files (in modules/, commands/, or elsewhere)
    if path.suffix == ".py":
        return _check_python_file(path)

    return False, None


def _find_skill_test(path: Path, tests_dir: Path) -> Path:
    """Find test file for a skill."""
    skill_name = path.parent.name.replace("-", "_")  # Convert hyphens to underscores
    candidates = [
        tests_dir / "unit" / "skills" / f"test_{skill_name}.py",
        tests_dir / "unit" / f"test_{skill_name}_skill.py",
        tests_dir / f"test_{skill_name}.py",
    ]
    return next((t for t in candidates if t.exists()), candidates[0])


def _find_python_test(path: Path, tests_dir: Path) -> Path:
    """Find test file for a Python implementation."""
    impl_name = path.stem
    candidates = [
        tests_dir / "unit" / f"test_{impl_name}.py",
        path.parent / f"test_{impl_name}.py",
        tests_dir / f"test_{impl_name}.py",
    ]
    found = next((t for t in candidates if t.exists()), None)
    if found is not None:
        return found
    # Tests grouped by subsystem (tests/unit/hooks/, tests/unit/validators/)
    # are a test for this file all the same. The test's directory must name
    # one of the file's directories below the plugin root:
    # tests/skills/test_base.py is no test of review/base.py.
    impl_dirs = path.parent.relative_to(tests_dir.parent).parts
    nested = sorted(
        t for t in tests_dir.rglob(f"test_{impl_name}.py") if t.parent.name in impl_dirs
    )
    return nested[0] if nested else candidates[0]


def find_test_file(impl_path: str, impl_type: str) -> Path | None:
    """Find the corresponding test file for an implementation file."""
    path = Path(impl_path)
    plugin_root = _find_plugin_root(path)
    if plugin_root is None:
        return None
    tests_dir = plugin_root / "tests"

    finders = {
        SKILL_FILE: _find_skill_test,
        PYTHON_FILE: _find_python_test,
    }

    finder = finders.get(impl_type)
    if finder:
        return finder(path, tests_dir)
    return None


def is_new_file(file_path: str) -> bool:
    """Check if the file doesn't exist yet (new implementation)."""
    return not Path(file_path).exists()


def format_tdd_bdd_reminder(impl_path: str, impl_type: str, test_path: Path) -> str:
    """Generate a TDD/BDD reminder message."""
    type_names = {
        SKILL_FILE: "skill",
        PYTHON_FILE: "Python implementation",
    }

    bdd_template = """
## BDD Test Template

```python
import pytest

class TestFeatureName:
    \"\"\"
    Feature: [Feature description]

    As a [stakeholder]
    I want [capability]
    So that [benefit]
    \"\"\"

    @pytest.mark.unit
    def test_scenario_describes_behavior(self):
        \"\"\"
        Scenario: [Clear scenario description]
        Given [initial context]
        When [action occurs]
        Then [expected outcome]
        \"\"\"
        # Arrange
        # Act
        # Assert
        pass
```
"""
    test_status = "Yes" if test_path.exists() else "NO - Write tests first!"
    template = bdd_template if not test_path.exists() else ""

    return f"""IRON LAW + BDD REMINDER

You are about to create/modify a {type_names.get(impl_type, "file")}: {impl_path}

The Iron Law states: NO IMPLEMENTATION WITHOUT A FAILING TEST FIRST

Expected test file: {test_path}
Test file exists: {test_status}

REQUIRED BEFORE IMPLEMENTATION:
1. Write a failing BDD-style test that describes the BEHAVIOR you want
2. Run the test to confirm it fails (RED phase)
3. Then write minimal implementation to make it pass (GREEN phase)
4. Refactor while keeping tests green (REFACTOR phase)
{template}
TDD/BDD Quick Reference:
- TDD: Test drives design through RED-GREEN-REFACTOR cycle
- BDD: Tests describe behavior with Given/When/Then scenarios
- Iron Law: Prevents "Cargo Cult TDD" where tests validate pre-conceived code

If tests already exist and you're extending functionality:
- Add a NEW failing test for the new behavior first
- Then implement to make it pass"""


def _gated_file(input_data: object) -> tuple[str, str] | None:
    """Return the file path and type this gate checks, or None to allow.

    A payload of the wrong shape, a tool other than Write/Edit/MultiEdit,
    or a file that is not implementation code is not gated.
    """
    # A payload of the wrong shape exits quietly, as in the sibling vow
    # hooks, instead of ending the hook with an AttributeError traceback.
    if not isinstance(input_data, dict):
        return None
    tool_name = input_data.get("tool_name", "")
    tool_input = input_data.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        return None  # not a Write/Edit payload this gate can read

    # Only check Write and Edit operations
    if tool_name not in ["Write", "Edit", "MultiEdit"]:
        return None

    file_path = tool_input.get("file_path", "")
    if not file_path:
        return None

    is_impl, impl_type = is_implementation_file(file_path)
    if not is_impl or impl_type is None:
        return None
    return file_path, impl_type


def _pre_tool_use(**fields: str) -> str:
    """Return the PreToolUse hook output carrying *fields*, as JSON."""
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", **fields}})


def _new_file_output(
    file_path: str, impl_type: str, test_path: Path, *, headless: bool
) -> tuple[str, list[str]]:
    """Return the hook output and stderr lines for a new untested file.

    Headless (-p) runs defer so the operator can resume and decide.
    Interactive runs allow the write with the reminder injected.
    """
    if headless:
        reason = (
            f"New {impl_type} '{Path(file_path).name}' has no tests. "
            f"Expected: {test_path}. "
            "Resume with --resume to write tests first or approve."
        )
        return (
            _pre_tool_use(permissionDecision="defer", permissionDecisionReason=reason),
            [f"[TDD/BDD Gate] Deferred: {file_path} (headless, no tests)"],
        )
    reminder = format_tdd_bdd_reminder(file_path, impl_type, test_path)
    return (
        _pre_tool_use(additionalContext=reminder),
        [
            f"[TDD/BDD Gate] New {impl_type} without tests: {file_path}",
            f"[TDD/BDD Gate] Expected test at: {test_path}",
        ],
    )


def main() -> None:
    """Run the TDD/BDD gate check.

    Every path exits 0: the gate reminds or defers and never blocks
    (exit 2 blocks since v2.1.90).
    """
    try:
        raw_input = sys.stdin.read()
        input_data = json.loads(raw_input)
    except (json.JSONDecodeError, OSError):
        sys.exit(0)

    gated = _gated_file(input_data)
    if gated is None:
        sys.exit(0)
    file_path, impl_type = gated

    test_path = find_test_file(file_path, impl_type)
    if test_path is None or test_path.exists():
        sys.exit(0)

    if is_new_file(file_path):
        # Detect headless (-p) mode via environment
        headless = input_data.get("headless", False) or bool(
            os.environ.get("CLAUDE_CODE_HEADLESS")
        )
        output, log_lines = _new_file_output(
            file_path, impl_type, test_path, headless=headless
        )
        print(output)
        for line in log_lines:
            print(line, file=sys.stderr)
        sys.exit(0)

    # Modifying an existing file without tests still gets a short reminder.
    msg = f"TDD/BDD Reminder: No test file found at {test_path}. Consider tests."
    print(_pre_tool_use(additionalContext=msg))
    sys.exit(0)


if __name__ == "__main__":
    main()
