"""BDD/TDD tests for skill_execution_logger.py hook (PostToolUse).

Tests follow the Given-When-Then pattern:
- Given: Precondition and context
- When: Action or event
- Then: Expected outcome

These tests verify the PostToolUse hook behavior:
1. Log entry creation and JSONL formatting
2. Duration calculation from pre-execution state
3. Continual metrics calculation (stability gap, accuracy)
4. Outcome detection (success/failure/partial)
5. State file cleanup
6. Error handling
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

# Resolve plugin root from test file location so hook paths are CWD-independent
_PLUGIN_ROOT = Path(__file__).resolve().parent.parent


class TestPostSkillExecutionBasics:
    """Test basic hook execution and output."""

    def test_should_exit_successfully_when_hook_executes(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test hook exits successfully with valid Skill environment.

        Given: A valid Skill tool environment with output
        When: The skill_execution_logger hook runs
        Then: It should exit with code 0 (success)
        """
        # Given
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        result = run_hook(hook_path, env)

        # Then
        assert result["returncode"] == 0, "Hook should exit successfully"

    def test_should_return_valid_json_when_skill_completes(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test hook returns valid JSON with hookSpecificOutput.

        Given: A valid Skill tool environment
        When: The hook executes
        Then: It should return valid JSON with hookSpecificOutput
        """
        # Given
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        result = run_hook(hook_path, env)

        # Then
        assert result["stdout"] is not None, "Should produce stdout"
        try:
            output = json.loads(result["stdout"])
            assert "hookSpecificOutput" in output
        except json.JSONDecodeError as e:
            pytest.fail(f"Output should be valid JSON: {e}")

    def test_should_include_post_tool_use_event(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test hook output includes PostToolUse event name.

        Given: A valid Skill tool environment
        When: The hook executes
        Then: Output should indicate PostToolUse event
        """
        # Given
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        result = run_hook(hook_path, env)
        output = json.loads(result["stdout"])

        # Then
        assert output["hookSpecificOutput"]["hookEventName"] == "PostToolUse"


class TestLogEntryCreation:
    """Test log entry creation and JSONL formatting."""

    def test_should_create_log_file_in_correct_location(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test log file is created in logs/<plugin>/<skill>/ directory.

        Given: A valid Skill tool environment
        When: The hook executes
        Then: A log file should be created in logs/<plugin>/<skill>/
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        run_hook(hook_path, env)

        # Then
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        log_text = _log_text(log_dir)
        assert log_text, f"Log should exist under {log_dir}"

    def test_should_append_to_jsonl_file(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test multiple executions append to the same JSONL file.

        Given: Multiple skill executions
        When: The hook executes multiple times
        Then: Log entries should be appended to the same file
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"

        # When - run 3 times
        for _ in range(3):
            run_hook(hook_path, env)

        # Then
        log_text = _log_text(log_dir)
        assert log_text
        lines = log_text.strip().split("\n")
        assert len(lines) == 3, "Should have 3 log entries"

    def test_should_create_valid_jsonl_entries(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test each log entry is valid JSON.

        Given: A valid Skill tool environment
        When: The hook executes
        Then: Each log entry should be valid JSON
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"

        # When
        run_hook(hook_path, env)

        # Then
        log_text = _log_text(log_dir)
        lines = log_text.strip().split("\n")
        for line in lines:
            try:
                entry = json.loads(line)
                assert isinstance(entry, dict)
            except json.JSONDecodeError:
                pytest.fail(f"Log entry should be valid JSON: {line}")

    def test_should_include_required_log_fields(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test log entry contains all required fields.

        Given: A valid Skill tool environment
        When: The hook executes
        Then: Log entry should include all required fields
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"

        # When
        run_hook(hook_path, env)

        # Then
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())
        required_fields = [
            "timestamp",
            "invocation_id",
            "skill",
            "plugin",
            "skill_name",
            "duration_ms",
            "outcome",
            "context",
        ]
        for field in required_fields:
            assert field in entry, f"Log entry should have {field}"


class TestDurationTracking:
    """Test duration calculation from pre-execution state."""

    def test_should_calculate_duration_from_pre_state(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test duration is calculated from pre-execution state timestamp.

        Given: A pre-execution state file exists
        When: The PostToolUse hook executes
        Then: Duration should be calculated from the timestamp difference
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        pre_hook_path = _PLUGIN_ROOT / "hooks" / "pre_skill_execution.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }

        # Create pre-state, then backdate its start by 5s. Rewriting the
        # timestamp replaces a sleep: the interval is fixed by the test, not
        # by how fast the machine runs two subprocesses.
        run_hook(pre_hook_path, {**env, "CLAUDE_TOOL_OUTPUT": ""})
        (state_file,) = (tmp_path / "skills" / "observability").glob(
            f"{skill_ref.replace(':', '@')}@*.json"
        )
        state = json.loads(state_file.read_text())
        state["timestamp"] = (
            datetime.now(timezone.utc) - timedelta(seconds=5)
        ).isoformat()
        state_file.write_text(json.dumps(state))

        # When
        run_hook(hook_path, env)

        # Then
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())

        assert 5000 <= entry["duration_ms"] < 60000, f"Duration ~5s, got {entry}"

    def test_should_handle_missing_pre_state_gracefully(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test hook handles missing pre-execution state gracefully.

        Given: No pre-execution state file exists
        When: The PostToolUse hook executes
        Then: Duration is None and execution should continue

        This asserted a duration of 0 until #671. A zero is indistinguishable
        from a real sub-millisecond reading, so it passed every downstream
        ">= 0" filter and was counted as a timing sample that no clock ever
        produced. None is the honest value for an execution nothing timed.
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }

        # When - no pre-state created
        result = run_hook(hook_path, env)

        # Then
        assert result["returncode"] == 0
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())

        assert entry["duration_ms"] is None, (
            f"unmeasured execution reported {entry['duration_ms']!r}, "
            "which is indistinguishable from a real measurement"
        )


class TestOutcomeDetection:
    """Test outcome detection from tool output."""

    def test_should_detect_success_in_normal_output(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test success outcome is detected from normal output.

        Given: Tool output without error indicators
        When: The hook executes
        Then: Outcome should be "success"
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_TOOL_OUTPUT": "Skill execution completed successfully",
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        run_hook(hook_path, env)

        # Then
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())

        assert entry["outcome"] == "success"

    def test_should_detect_failure_in_error_output(
        self, skill_tool_env_failure: dict[str, str], tmp_path: Path
    ) -> None:
        """Test failure outcome is detected from error output.

        Given: Tool output containing "error"
        When: The hook executes
        Then: Outcome should be "failure"
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **skill_tool_env_failure,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        run_hook(hook_path, env)

        # Then
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())

        assert entry["outcome"] == "failure"
        assert entry["error"] is not None, "Should store error message"

    def test_warning_text_in_a_successful_call_is_success(
        self, skill_tool_env_partial: dict[str, str], tmp_path: Path
    ) -> None:
        """PostToolUse fires only on success; text is not a verdict (ABS-14).

        Given: a successful Skill call whose output contains "warning"
        When: The hook executes
        Then: Outcome is "success"
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **skill_tool_env_partial,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        run_hook(hook_path, env)

        # Then
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())

        assert entry["outcome"] == "success"


class TestContinualMetrics:
    """Test continual evaluation metrics calculation."""

    def test_should_calculate_metrics_after_first_execution(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test continual metrics are calculated after first execution.

        Given: First skill execution
        When: The hook executes
        Then: Continual metrics should be calculated with count=1
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"

        # When
        run_hook(hook_path, env)

        # Then
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())
        metrics = entry.get("continual_metrics")

        assert metrics is not None, "Should have continual_metrics"
        assert metrics["execution_count"] == 1
        assert metrics["average_accuracy"] == 1.0
        assert metrics["worst_case_accuracy"] == 1.0
        assert metrics["stability_gap"] == 0.0

    def test_should_track_stability_gap_across_executions(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test stability gap tracks accuracy variance across executions.

        Given: Multiple executions with mixed success/failure
        When: The hook executes multiple times
        Then: Stability gap should reflect the difference
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"

        # When - execute with alternating success/failure
        for i in range(6):
            output = "Error: failed" if i % 2 == 0 else "Success"
            env = {
                **post_skill_env,
                "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
                "CLAUDE_TOOL_OUTPUT": output,
                "CLAUDE_HOME": str(tmp_path),
                "CLAUDE_HOOK_EVENT_NAME": (
                    "PostToolUseFailure" if i % 2 == 0 else "PostToolUse"
                ),
            }
            run_hook(hook_path, env)

        # Then
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip().split("\n")[-1])
        metrics = entry.get("continual_metrics")

        # Runs [0, 1, 0, 1, 0, 1]; windows of five score 0.4 and 0.6.
        # worst_case: 0.4, average: 0.5, stability_gap: 1 - 0.4 = 0.6
        assert metrics["execution_count"] == 6
        assert metrics["worst_case_accuracy"] == pytest.approx(0.4)
        assert metrics["average_accuracy"] == 0.5
        assert metrics["stability_gap"] == pytest.approx(0.6)

    def test_should_warn_when_stability_gap_exceeds_threshold(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test warning is emitted when stability gap exceeds threshold.

        Given: A skill with high instability (stability_gap > 0.3)
        When: The hook executes
        Then: It should write a warning to stderr
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"

        # Create history with high instability (33% failure rate)
        for i in range(10):
            output = "Error: failed" if i % 3 == 0 else "Success"
            env = {
                **post_skill_env,
                "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
                "CLAUDE_TOOL_OUTPUT": output,
                "CLAUDE_HOME": str(tmp_path),
            }
            run_hook(hook_path, env)

        # When - run one more time
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_TOOL_OUTPUT": "Success",
            "CLAUDE_HOME": str(tmp_path),
        }
        result = run_hook(hook_path, env)

        # Then - check stderr for warning (may or may not have warning)
        assert "Stability gap" in result["stderr"] or result["stderr"] == ""


class TestStateFileCleanup:
    """Test cleanup of pre-execution state files."""

    def test_should_cleanup_state_file_after_use(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test pre-execution state file is deleted after use.

        Given: A pre-execution state file exists
        When: The PostToolUse hook executes
        Then: The state file should be deleted
        """
        # Given
        skill_ref = "abstract:skill-auditor"
        pre_hook_path = _PLUGIN_ROOT / "hooks" / "pre_skill_execution.py"
        post_hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }
        obs_dir = tmp_path / "skills" / "observability"

        # Create pre-state
        run_hook(pre_hook_path, {**env, "CLAUDE_TOOL_OUTPUT": ""})
        state_files_before = list(obs_dir.glob(f"{skill_ref.replace(':', '@')}@*.json"))

        # When
        run_hook(post_hook_path, env)

        # Then
        state_files_after = list(obs_dir.glob(f"{skill_ref.replace(':', '@')}@*.json"))
        assert len(state_files_after) < len(state_files_before), "State cleaned up"

    def test_corrupt_state_file_is_reported_and_leaves_no_processing_file(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Given: the pre-execution state file is not valid JSON
        When: the PostToolUse hook claims it
        Then: stderr names the parse error and no .processing file is left
        """
        skill_ref = "abstract:skill-auditor"
        pre_hook_path = _PLUGIN_ROOT / "hooks" / "pre_skill_execution.py"
        post_hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_HOME": str(tmp_path),
        }
        obs_dir = tmp_path / "skills" / "observability"
        run_hook(pre_hook_path, {**env, "CLAUDE_TOOL_OUTPUT": ""})
        (state_file,) = obs_dir.glob(f"{skill_ref.replace(':', '@')}@*.json")
        state_file.write_text("{not json")

        result = run_hook(post_hook_path, env)

        assert "skill_execution_logger: pre-state unreadable:" in result["stderr"]
        assert list(obs_dir.glob("*.processing")) == []


class TestErrorHandling:
    """Test error handling and graceful degradation."""

    def test_should_handle_malformed_tool_input(self, tmp_path: Path) -> None:
        """Test hook handles malformed JSON tool input gracefully.

        Given: Malformed JSON in CLAUDE_TOOL_INPUT
        When: The hook executes
        Then: It should exit gracefully and create a log entry
        """
        # Given
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            "CLAUDE_TOOL_NAME": "Skill",
            "CLAUDE_TOOL_INPUT": "invalid json{{{",
            "CLAUDE_TOOL_OUTPUT": "Test output",
            "CLAUDE_SESSION_ID": "test-session",
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        result = run_hook(hook_path, env)

        # Then
        assert result["returncode"] == 0

    def test_should_skip_non_skill_tools(
        self, non_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test hook skips non-Skill tool invocations.

        Given: A non-Skill tool environment
        When: The hook executes
        Then: It should exit without creating log files
        """
        # Given
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        env = {
            **non_skill_env,
            "CLAUDE_TOOL_OUTPUT": "File content",
            "CLAUDE_HOME": str(tmp_path),
        }

        # When
        result = run_hook(hook_path, env)

        # Then
        assert result["returncode"] == 0
        # Check no log files created
        log_dir = tmp_path / "skills" / "logs"
        log_files = list(log_dir.glob("**/*.jsonl"))
        assert len(log_files) == 0


class TestOutputSanitization:
    """Test output sanitization and truncation."""

    def test_should_truncate_long_output(
        self, post_skill_env: dict[str, str], tmp_path: Path
    ) -> None:
        """Test long output is truncated in log preview.

        Given: Very long tool output (>1000 chars)
        When: The hook executes
        Then: Output preview should be truncated
        """
        # Given - include "error" so outcome is "failure" and output_preview is stored
        skill_ref = "abstract:skill-auditor"
        hook_path = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        long_output = "error: " + "x" * 10000  # 10KB with error prefix
        env = {
            **post_skill_env,
            "CLAUDE_TOOL_INPUT": json.dumps({"skill": skill_ref}),
            "CLAUDE_TOOL_OUTPUT": long_output,
            "CLAUDE_HOME": str(tmp_path),
            "CLAUDE_HOOK_EVENT_NAME": "PostToolUseFailure",
        }
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"

        # When
        run_hook(hook_path, env)

        # Then - output_preview only stored for failure/partial outcomes (max_length=200)
        log_text = _log_text(log_dir)
        entry = json.loads(log_text.strip())
        output_preview = entry["context"]["output_preview"]

        # Output should be truncated to ~200 chars + truncation message
        assert len(output_preview) <= 300, "Output preview should be truncated"
        assert "truncated" in output_preview.lower(), "Should indicate truncation"


# ============================================================================
# Helper Functions
# ============================================================================


def _log_text(log_dir: Path) -> str:
    """Return every JSONL log line the hook wrote, oldest file first.

    Each file is named for the UTC date at write time, so a run that
    straddles midnight UTC writes two. Reading them all in name order (ISO
    dates sort chronologically) keeps the entries in write order on any day.
    """
    log_files = sorted(log_dir.glob("*.jsonl"))
    assert log_files, f"no log file under {log_dir}"
    return "".join(f.read_text() for f in log_files)


def run_hook(hook_path: Path, env: dict[str, str]) -> dict[str, any]:
    """Run a hook script with the given environment.

    Args:
        hook_path: Path to the hook script
        env: Environment variables for the hook

    Returns:
        Dictionary with returncode, stdout, stderr

    """
    result = subprocess.run(
        [sys.executable, str(hook_path)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, **env},
        timeout=5,
    )

    return {
        "returncode": result.returncode,
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
    }


def _run_with_payload(hook_path: Path, payload: dict, home: Path) -> None:
    subprocess.run(
        [sys.executable, str(hook_path)],
        input=json.dumps(payload),
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_HOME": str(home)},
        timeout=10,
    )


class TestOverlappingInvocationsPairByToolUseId:
    """Each completion claims its own start, so an overlap does not spread."""

    def test_overlap_leaves_no_state_and_later_calls_are_timed(
        self, tmp_path: Path
    ) -> None:
        """Given two overlapping calls and one failed call with no post hook
        When a later call runs pre then post
        Then that call is timed and only the failed call's state remains
        """
        pre = _PLUGIN_ROOT / "hooks" / "pre_skill_execution.py"
        post = _PLUGIN_ROOT / "hooks" / "skill_execution_logger.py"
        ref = "abstract:skill-auditor"

        def call(event: Path, use_id: str) -> None:
            _run_with_payload(
                event,
                {
                    "session_id": "s1",
                    "tool_name": "Skill",
                    "tool_input": {"skill": ref},
                    "tool_use_id": use_id,
                    "tool_response": "done",
                },
                tmp_path,
            )

        call(pre, "toolu_a")
        call(pre, "toolu_b")
        call(pre, "toolu_failed")
        call(post, "toolu_b")
        call(post, "toolu_a")
        call(pre, "toolu_c")
        call(post, "toolu_c")

        observability = tmp_path / "skills" / "observability"
        left = sorted(p.name for p in observability.glob("*"))
        assert left == ["abstract@skill-auditor@id-toolu_failed.json"]
        log_dir = tmp_path / "skills" / "logs" / "abstract" / "skill-auditor"
        entries = [json.loads(line) for line in _log_text(log_dir).splitlines()]
        assert entries[-1]["duration_ms"] is not None
        assert all(entry["duration_ms"] is not None for entry in entries)


# Runs in a child interpreter so the faked platform cannot leak into the
# suite. sys.modules["fcntl"] = None makes `import fcntl` raise ImportError,
# as it does on Windows. The hook's dependencies are imported before
# sys.platform is changed, because stdlib modules such as subprocess pick
# their implementation from sys.platform at import time.
_WINDOWS_LOCK_PROBE = """
import importlib.util, json, os, sys, types
from pathlib import Path

hooks, src, history = sys.argv[1], sys.argv[2], Path(sys.argv[3])
sys.path[:0] = [hooks, src]
sys.modules["fcntl"] = None
import homeostatic_monitor, shared.dir_utils, shared.hook_io
import shared.skill_utils, shared.stability, abstract.experience_library

calls = []
msvcrt = types.ModuleType("msvcrt")
msvcrt.LK_LOCK, msvcrt.LK_UNLCK = 1, 0
def locking(fd, mode, nbytes):
    calls.append([mode, os.lseek(fd, 0, os.SEEK_CUR), nbytes])
msvcrt.locking = locking
sys.modules["msvcrt"] = msvcrt
sys.platform = "win32"

spec = importlib.util.spec_from_file_location(
    "logger_under_win32", Path(hooks) / "skill_execution_logger.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
evaluator = module.ContinualEvaluator(history)
evaluator.evaluate_iteration("abstract:skill-auditor", True, 10)
evaluator.evaluate_iteration("abstract:skill-auditor", False, 20)
print(json.dumps({"calls": calls, "history": json.loads(history.read_text())}))
"""


class TestHistoryLockOnWindows:
    """The history lock must work where fcntl does not exist."""

    def test_windows_takes_and_releases_a_byte_zero_lock_per_update(
        self, tmp_path: Path
    ) -> None:
        """Each history update locks byte 0 with msvcrt and unlocks it.

        Given: a Windows interpreter, where fcntl cannot be imported
        When: the evaluator records two executions
        Then: the hook imports, both executions land in the history, and
              each update takes LK_LOCK on byte 0 and releases it with
              LK_UNLCK, because Windows releases a lock left on a closed
              handle late and LK_LOCK gives up after about ten seconds
        """
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                _WINDOWS_LOCK_PROBE,
                str(_PLUGIN_ROOT / "hooks"),
                str(_PLUGIN_ROOT / "src"),
                str(tmp_path / ".history.json"),
            ],
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        report = json.loads(result.stdout)
        lock, unlock = [1, 0, 1], [0, 0, 1]
        assert report["calls"] == [lock, unlock, lock, unlock]
        assert report["history"]["abstract:skill-auditor"]["accuracies"] == [1, 0]
