"""Tests for hook_to_hookify conversion tool."""

import argparse
import ast
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

# Import will work when module is installed
try:
    from scripts.hook_to_hookify import (
        DEFAULT_MAX_COMPLEXITY,
        DEFAULT_MIN_CONFIDENCE,
        ExtractedPattern,
        HookAnalysis,
        HookAnalyzer,
        _detect_tool_event,
        _parse_and_analyze,
        _write_output,
        analyze_hook,
        generate_hookify_rule,
    )
except ImportError:
    import sys

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from scripts.hook_to_hookify import (
        DEFAULT_MAX_COMPLEXITY,
        DEFAULT_MIN_CONFIDENCE,
        ExtractedPattern,
        HookAnalysis,
        HookAnalyzer,
        _detect_tool_event,
        _parse_and_analyze,
        _write_output,
        analyze_hook,
        generate_hookify_rule,
    )


sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.config_loader import ConfigLoader  # noqa: E402 - path injected above

from scripts import hook_to_hookify as hook_to_hookify_module  # noqa: E402 - sys.path modified above


def _parse_generated_rule(rule: str) -> tuple[dict, str]:
    """Load a generated rule the way hookify itself loads one.

    Uses ConfigLoader's own parser, so a rule that this returns is a rule
    hookify can run. Asserting on the generated string instead is what let
    a converter ship output that never loaded.
    """
    return ConfigLoader()._parse_markdown(rule)


class TestHookAnalyzer:
    """Test AST-based pattern extraction."""

    def test_extracts_regex_pattern(self):
        """Given a hook with re.search, extracts the regex pattern."""
        code = """
import re
def hook(context):
    if re.search(r"rm -rf", context["command"]):
        return {"action": "block"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert len(analyzer.patterns) == 1
        assert analyzer.patterns[0].pattern_type == "regex"
        assert analyzer.patterns[0].pattern == "rm -rf"

    def test_extracts_contains_pattern(self):
        """Given a hook with 'in' check, extracts contains pattern."""
        code = """
def hook(context):
    if "sudo" in context["command"]:
        return {"action": "warn"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert len(analyzer.patterns) == 1
        assert analyzer.patterns[0].pattern_type == "contains"
        assert analyzer.patterns[0].pattern == "sudo"

    def test_extracts_startswith_pattern(self):
        """Given a hook with startswith, extracts pattern."""
        code = """
def hook(context):
    if context["command"].startswith("git push"):
        return {"action": "warn"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert len(analyzer.patterns) == 1
        assert analyzer.patterns[0].pattern_type == "starts_with"
        assert analyzer.patterns[0].pattern == "git push"

    def test_detects_file_io_complexity(self):
        """Given a hook with file I/O, marks as complex."""
        code = """
def hook(context):
    with open("file.txt") as f:
        data = f.read()
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert analyzer.has_file_io
        assert analyzer.complexity >= 2


class TestAnalyzeHook:
    """Test full hook file analysis."""

    def test_analyzes_simple_hook(self):
        """Given a simple pattern-based hook, marks as convertible."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import re
def hook(context):
    if re.search(r"dangerous", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        analysis = analyze_hook(path)
        path.unlink()

        assert analysis.convertible
        assert len(analysis.patterns) == 1

    def test_marks_network_hook_unconvertible(self):
        """Given a hook with network calls, marks as not convertible."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import requests
def hook(context):
    response = requests.get("http://api.example.com")
    return response.json()
""")
            f.flush()
            path = Path(f.name)

        analysis = analyze_hook(path)
        path.unlink()

        assert not analysis.convertible
        assert "network" in analysis.reason.lower()


class TestGenerateHookifyRule:
    """Test hookify rule generation."""

    def test_generates_simple_rule(self):
        """Given analysis with one pattern, generates valid rule."""
        analysis = HookAnalysis(
            file_path=Path("test_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="regex",
                    pattern="rm -rf /",
                    field="command",
                )
            ],
            convertible=True,
        )

        rule = generate_hookify_rule(analysis)

        assert "name: test-hook" in rule
        assert "event: bash" in rule
        assert "pattern: 'rm -rf /'" in rule

        # Substring assertions cannot tell a usable rule from an unusable
        # one. Every rule this generator produced was missing the required
        # "enabled" field, so ConfigLoader rejected all of them, and these
        # three assertions passed the whole time.
        frontmatter, _ = _parse_generated_rule(rule)
        assert frontmatter["name"] == "test-hook"
        assert frontmatter["event"] == "bash"
        assert frontmatter["enabled"] is True

    @pytest.mark.parametrize("pyyaml", [True, False], ids=["pyyaml", "stdlib"])
    def test_a_regex_with_a_quote_loads_as_written(self, tmp_path, monkeypatch, pyyaml):
        """A ' inside the pattern must not close the YAML scalar early.

        The rule_guard hook runs on system Python, often without PyYAML, so
        the stdlib parser is the path most installs load a rule through.
        """
        if not pyyaml:
            monkeypatch.setattr("core.config_loader.yaml", None)
        analysis = HookAnalysis(
            file_path=Path("quote_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="regex", pattern="don't push", field="command"
                )
            ],
            convertible=True,
        )
        rule_file = tmp_path / "quote-hook.md"
        rule_file.write_text(generate_hookify_rule(analysis))

        assert ConfigLoader().load_rule(rule_file).pattern == "don't push"

    def test_condition_patterns_with_quotes_load_as_written(self):
        """Every condition pattern is escaped, not only the single-regex form."""
        analysis = HookAnalysis(
            file_path=Path("multi_quote.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains", pattern="it's", field="command"
                ),
                ExtractedPattern(pattern_type="regex", pattern="'rm'", field="command"),
            ],
            convertible=True,
        )

        frontmatter, _ = _parse_generated_rule(generate_hookify_rule(analysis))

        patterns = [cond["pattern"] for cond in frontmatter["conditions"]]
        assert patterns == ["it's", "'rm'"]

    def test_generates_conditions_for_multiple_patterns(self):
        """Given analysis with multiple patterns, generates conditions."""
        analysis = HookAnalysis(
            file_path=Path("multi_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="sudo",
                    field="command",
                ),
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="rm",
                    field="command",
                ),
            ],
            convertible=True,
        )

        rule = generate_hookify_rule(analysis)

        assert "conditions:" in rule
        assert "operator: contains" in rule


class TestHookAnalyzerEdgeCases:
    """Test edge cases and additional patterns."""

    def test_extracts_endswith_pattern(self):
        """Given a hook with endswith, extracts pattern."""
        code = """
def hook(context):
    if context["file_path"].endswith(".py"):
        return {"action": "warn"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert len(analyzer.patterns) == 1
        assert analyzer.patterns[0].pattern_type == "ends_with"
        assert analyzer.patterns[0].pattern == ".py"

    def test_extracts_equality_pattern(self):
        """Given a hook with equality check, extracts equals pattern."""
        code = """
def hook(context):
    if context["command"] == "rm -rf /":
        return {"action": "block"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert len(analyzer.patterns) == 1
        assert analyzer.patterns[0].pattern_type == "equals"
        assert analyzer.patterns[0].pattern == "rm -rf /"

    def test_inequality_check_is_not_extracted_as_equals_pattern(self):
        """Given a guard clause using !=, no equals pattern is extracted.

        `if tool_name != "Bash": return` skips Bash-free calls; turning it
        into an `equals "Bash"` rule inverts what the hook does.
        """
        code = """
def hook(context):
    if context["tool_name"] != "Bash":
        return None
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert analyzer.patterns == []

    def test_detects_network_complexity(self):
        """Given a hook with HTTP calls, marks as complex with network."""
        code = """
import requests
def hook(context):
    response = requests.get("http://example.com")
    return response
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert analyzer.has_network
        assert analyzer.complexity >= 5

    def test_guesses_content_field(self):
        """Given variable named 'content', guesses content field."""
        code = """
def hook(context):
    if "password" in context["content"]:
        return {"action": "block"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        assert len(analyzer.patterns) == 1
        assert analyzer.patterns[0].field == "content"

    def test_guesses_file_path_field(self):
        """Given variable named 'file_path', guesses file_path field."""
        code = """
def hook(context):
    file_path = context["file"]
    if ".env" in file_path:
        return {"action": "block"}
"""
        tree = ast.parse(code)
        analyzer = HookAnalyzer()
        analyzer.visit(tree)

        # Should detect the pattern and guess field from variable name
        assert len(analyzer.patterns) >= 1


class TestAnalyzeHookEdgeCases:
    """Test error handling and edge cases in analyze_hook."""

    def test_handles_syntax_error_gracefully(self):
        """Given invalid Python syntax, returns unconvertible analysis."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("def invalid syntax here")
            f.flush()
            path = Path(f.name)

        analysis = analyze_hook(path)
        path.unlink()

        assert not analysis.convertible
        assert "parse" in analysis.reason.lower() or "syntax" in analysis.reason.lower()

    def test_marks_no_patterns_as_unconvertible(self):
        """Given hook with no extractable patterns, marks unconvertible."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
def hook(context):
    # Does nothing recognizable
    return None
""")
            f.flush()
            path = Path(f.name)

        analysis = analyze_hook(path)
        path.unlink()

        assert not analysis.convertible
        assert "no extractable" in analysis.reason.lower()


class TestGenerateHookifyRuleEdgeCases:
    """Test edge cases in rule generation."""

    def test_returns_empty_for_unconvertible(self):
        """Given unconvertible analysis, returns empty string."""
        analysis = HookAnalysis(
            file_path=Path("complex.py"),
            convertible=False,
            reason="Too complex",
        )

        rule = generate_hookify_rule(analysis)

        assert rule == ""

    def test_generates_single_non_regex_pattern(self):
        """Given single non-regex pattern, generates conditions block."""
        analysis = HookAnalysis(
            file_path=Path("contains_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="sudo",
                    field="command",
                )
            ],
            convertible=True,
        )

        rule = generate_hookify_rule(analysis)

        assert "conditions:" in rule
        assert "operator: contains" in rule
        assert "field: command" in rule


class TestDefaultThresholds:
    """Test that default threshold constants exist and have expected values."""

    def test_default_max_complexity_exists(self):
        """Default max complexity constant should be 10."""
        assert DEFAULT_MAX_COMPLEXITY == 10

    def test_default_min_confidence_exists(self):
        """Default min confidence constant should be 0.7."""
        assert DEFAULT_MIN_CONFIDENCE == 0.7

    def test_analyze_hook_uses_default_max_complexity(self):
        """Without explicit threshold, analyze_hook uses DEFAULT_MAX_COMPLEXITY."""
        # A hook with complexity exactly at the default threshold (10)
        # should be marked unconvertible (> 10 fails, but we need > threshold)
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import re
def hook(context):
    if re.search(r"dangerous", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Simple hook has low complexity, should be convertible with default
        analysis = analyze_hook(path)
        path.unlink()

        assert analysis.convertible
        assert analysis.complexity_score <= DEFAULT_MAX_COMPLEXITY

    def test_analyze_hook_uses_default_min_confidence(self):
        """Without explicit threshold, analyze_hook uses DEFAULT_MIN_CONFIDENCE."""
        # An equality pattern has confidence 0.8 which is above default 0.7
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
def hook(context):
    if context["command"] == "rm -rf /":
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        analysis = analyze_hook(path)
        path.unlink()

        assert analysis.convertible
        # All patterns should survive the default 0.7 confidence filter
        assert len(analysis.patterns) == 1
        assert analysis.patterns[0].confidence >= DEFAULT_MIN_CONFIDENCE


class TestCustomMaxComplexity:
    """Test that --max-complexity / max_complexity param affects decisions."""

    def test_lower_max_complexity_rejects_simple_hook(self):
        """A hook at complexity 0 is rejected when max_complexity is -1."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import re
def hook(context):
    if re.search(r"danger", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Even complexity 0 exceeds a threshold of -1
        analysis = analyze_hook(path, max_complexity=-1)
        path.unlink()

        assert not analysis.convertible
        assert "complex" in analysis.reason.lower()

    def test_higher_max_complexity_accepts_moderate_hook(self):
        """A hook within custom max complexity should be convertible."""
        # Same file I/O hook but with a generous threshold
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import re
def hook(context):
    with open("config.txt") as f:
        data = f.read()
    if re.search(r"danger", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # File I/O hook is normally unconvertible due to has_file_io,
        # but we test with a very high threshold. Note: file I/O still
        # blocks conversion independently, so use a pure complexity test.
        analysis = analyze_hook(path, max_complexity=100)
        path.unlink()

        # File I/O still blocks independently, but complexity check passes
        # The hook is unconvertible due to file I/O, not complexity
        assert not analysis.convertible
        assert "file" in analysis.reason.lower()

    def test_complexity_exactly_at_threshold_is_convertible(self):
        """Hook with complexity == max_complexity should be convertible."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import re
def hook(context):
    if re.search(r"danger", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Simple hook has complexity 0, set threshold to 0 (== is OK)
        analysis = analyze_hook(path, max_complexity=0)
        path.unlink()

        assert analysis.convertible

    def test_complexity_above_threshold_is_unconvertible(self):
        """Hook with complexity > max_complexity should be unconvertible."""
        # This hook has file I/O giving it complexity >= 2
        # We use a hook that only adds complexity without file_io/network
        # to test pure complexity threshold
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            # open() adds complexity 2 via file_io detection, but we need
            # a test that triggers complexity > threshold without file_io.
            # A regex pattern itself doesn't add complexity. Let's create
            # a hook that has multiple open/read calls but test via
            # the max_complexity param. Actually, since file_io is checked
            # before complexity, we need to craft this carefully.
            #
            # We'll write a hook with patterns only (no file_io/network)
            # and set max_complexity=0 so the analyzer's complexity of 0
            # is NOT > 0, so it passes. But if we set max_complexity=-1,
            # complexity 0 > -1 so it fails.
            f.write("""
# PreToolUse
import re
def hook(context):
    if re.search(r"danger", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # complexity is 0 for this hook, but threshold of -1 makes 0 > -1
        analysis = analyze_hook(path, max_complexity=-1)
        path.unlink()

        assert not analysis.convertible
        assert "complex" in analysis.reason.lower()


class TestCustomMinConfidence:
    """Test that --min-confidence / min_confidence param filters patterns."""

    def test_high_min_confidence_filters_low_confidence_patterns(self):
        """Patterns below min_confidence should be filtered out."""
        # Equality pattern has confidence 0.8, contains has 0.85
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
def hook(context):
    if context["command"] == "rm -rf /":
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Equality pattern has confidence 0.8; with min_confidence=0.9,
        # it should be filtered out
        analysis = analyze_hook(path, min_confidence=0.9)
        path.unlink()

        assert len(analysis.patterns) == 0
        # With no patterns left, it should be unconvertible
        assert not analysis.convertible

    def test_low_min_confidence_keeps_all_patterns(self):
        """All patterns should be kept when min_confidence is very low."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
def hook(context):
    if context["command"] == "rm -rf /":
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Equality pattern has confidence 0.8; with min_confidence=0.1,
        # it should be kept
        analysis = analyze_hook(path, min_confidence=0.1)
        path.unlink()

        assert len(analysis.patterns) == 1
        assert analysis.convertible

    def test_min_confidence_at_exact_value_keeps_pattern(self):
        """Pattern with confidence == min_confidence should be kept."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
def hook(context):
    if context["command"] == "rm -rf /":
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Equality pattern has confidence 0.8; min_confidence=0.8 should keep it
        analysis = analyze_hook(path, min_confidence=0.8)
        path.unlink()

        assert len(analysis.patterns) == 1
        assert analysis.convertible

    def test_mixed_confidence_filters_only_low(self):
        """Only patterns below min_confidence should be removed."""
        with tempfile.NamedTemporaryFile(suffix=".py", delete=False, mode="w") as f:
            f.write("""
# PreToolUse
import re
def hook(context):
    if context["command"] == "rm -rf /":
        pass
    if re.search(r"sudo", context["command"]):
        return {"action": "block"}
""")
            f.flush()
            path = Path(f.name)

        # Equality has confidence 0.8, regex has confidence 0.9
        # With min_confidence=0.85, only regex should survive
        analysis = analyze_hook(path, min_confidence=0.85)
        path.unlink()

        assert len(analysis.patterns) == 1
        assert analysis.patterns[0].pattern_type == "regex"
        assert analysis.patterns[0].confidence >= 0.85


class TestCLIThresholdArgs:
    """Test CLI argument parsing for thresholds."""

    def test_cli_accepts_max_complexity_arg(self):
        """The argparse parser should accept --max-complexity."""
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.hook_to_hookify",
                "--help",
            ],
            capture_output=True,
            text=True,
            cwd=str(Path(__file__).parent.parent),
        )
        assert "--max-complexity" in result.stdout

    def test_cli_accepts_min_confidence_arg(self):
        """The argparse parser should accept --min-confidence."""
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "scripts.hook_to_hookify",
                "--help",
            ],
            capture_output=True,
            text=True,
            cwd=str(Path(__file__).parent.parent),
        )
        assert "--min-confidence" in result.stdout


class TestDetectToolEvent:
    """Test tool-type detection from pattern fields."""

    def test_command_patterns_map_to_bash(self):
        """Given patterns on 'command' field, returns 'bash' event."""
        analysis = HookAnalysis(
            file_path=Path("cmd_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="regex",
                    pattern="rm -rf",
                    field="command",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "bash"

    def test_file_path_patterns_map_to_file(self):
        """Given patterns on 'file_path' field, returns 'file' event."""
        analysis = HookAnalysis(
            file_path=Path("path_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="ends_with",
                    pattern=".env",
                    field="file_path",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "file"

    def test_content_patterns_map_to_file(self):
        """Given patterns on 'content' field, returns 'file' event."""
        analysis = HookAnalysis(
            file_path=Path("content_hook.py"),
            hook_type="PostToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="password",
                    field="content",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "file"

    def test_new_text_patterns_map_to_file(self):
        """Given patterns on 'new_text' field, returns 'file' event."""
        analysis = HookAnalysis(
            file_path=Path("write_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="regex",
                    pattern="API_KEY",
                    field="new_text",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "file"

    def test_old_text_patterns_map_to_file(self):
        """Given patterns on 'old_text' field, returns 'file' event."""
        analysis = HookAnalysis(
            file_path=Path("edit_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="TODO",
                    field="old_text",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "file"

    def test_mixed_fields_fall_back_to_bash(self):
        """Given patterns on both command and file fields, returns 'bash'."""
        analysis = HookAnalysis(
            file_path=Path("mixed_hook.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="sudo",
                    field="command",
                ),
                ExtractedPattern(
                    pattern_type="ends_with",
                    pattern=".py",
                    field="file_path",
                ),
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "bash"

    def test_session_start_maps_to_prompt(self):
        """Given SessionStart hook type, returns 'prompt' event."""
        analysis = HookAnalysis(
            file_path=Path("session_hook.py"),
            hook_type="SessionStart",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="hello",
                    field="user_prompt",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "prompt"

    def test_stop_maps_to_stop(self):
        """Given Stop hook type, returns 'stop' event."""
        analysis = HookAnalysis(
            file_path=Path("stop_hook.py"),
            hook_type="Stop",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="done",
                    field="command",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "stop"

    def test_no_patterns_defaults_to_bash(self):
        """Given no patterns, returns 'bash' as the safe default."""
        analysis = HookAnalysis(
            file_path=Path("empty_hook.py"),
            hook_type="PreToolUse",
            patterns=[],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "bash"

    def test_multiple_file_patterns_map_to_file(self):
        """Given multiple patterns all on file fields, returns 'file'."""
        analysis = HookAnalysis(
            file_path=Path("multi_file_hook.py"),
            hook_type="PostToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="ends_with",
                    pattern=".env",
                    field="file_path",
                ),
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="API_KEY",
                    field="content",
                ),
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "file"

    def test_user_prompt_field_defaults_to_bash(self):
        """Given user_prompt field on PreToolUse, defaults to 'bash'.

        The user_prompt field is not a file field or command field,
        so it does not trigger either detection path, resulting in
        the bash default.
        """
        analysis = HookAnalysis(
            file_path=Path("prompt_check.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="please",
                    field="user_prompt",
                )
            ],
            convertible=True,
        )

        assert _detect_tool_event(analysis) == "bash"


class TestGenerateHookifyRuleToolEvent:
    """Test that generate_hookify_rule uses tool-type detection."""

    def test_file_hook_generates_file_event(self):
        """Given PreToolUse hook with file_path pattern, generates file event."""
        analysis = HookAnalysis(
            file_path=Path("protect_env.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="ends_with",
                    pattern=".env",
                    field="file_path",
                )
            ],
            convertible=True,
        )

        rule = generate_hookify_rule(analysis)

        assert "event: file" in rule
        assert "event: bash" not in rule

    def test_command_hook_generates_bash_event(self):
        """Given PreToolUse hook with command pattern, generates bash event."""
        analysis = HookAnalysis(
            file_path=Path("block_rm.py"),
            hook_type="PreToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="regex",
                    pattern="rm -rf",
                    field="command",
                )
            ],
            convertible=True,
        )

        rule = generate_hookify_rule(analysis)

        assert "event: bash" in rule

    def test_content_hook_generates_file_event(self):
        """Given PostToolUse hook with content pattern, generates file event."""
        analysis = HookAnalysis(
            file_path=Path("scan_content.py"),
            hook_type="PostToolUse",
            patterns=[
                ExtractedPattern(
                    pattern_type="contains",
                    pattern="password",
                    field="content",
                )
            ],
            convertible=True,
        )

        rule = generate_hookify_rule(analysis)

        assert "event: file" in rule


class TestFieldInferenceFromVariableNames:
    """Feature: guessing the hookify context field a pattern reads."""

    def test_guesses_user_prompt_field(self):
        """
        GIVEN a pattern read from a variable named for the prompt
        WHEN the analyzer infers the field
        THEN it picks user_prompt

        The prompt branch sits last in the name ladder, so an earlier
        branch widening its substring silently steals every prompt rule
        and points it at the wrong context field.
        """
        code = """
def hook(context):
    user_prompt = context["prompt"]
    if "ignore previous" in user_prompt:
        return {"action": "block"}
"""
        analyzer = HookAnalyzer()
        analyzer.visit(ast.parse(code))

        assert analyzer.patterns[0].field == "user_prompt"

    def test_unrecognized_variable_name_falls_back_to_command(self):
        """
        GIVEN a pattern read from a variable no rule names
        WHEN the analyzer infers the field
        THEN it falls back to command

        bash is the event most hooks convert to, so command is the
        fallback that makes a converted rule run rather than match an
        empty field.
        """
        code = """
def hook(context):
    thing = context["whatever"]
    if "danger" in thing:
        return {"action": "block"}
"""
        analyzer = HookAnalyzer()
        analyzer.visit(ast.parse(code))

        assert analyzer.patterns[0].field == "command"


class TestHookTypeDetection:
    """Feature: deciding which Claude Code event a hook file serves."""

    def test_a_file_naming_no_event_and_mentioning_none_is_unconvertible(
        self, tmp_path
    ):
        """
        GIVEN a hook whose filename and body name no event
        WHEN analyze_hook runs
        THEN it is marked unconvertible with the detection reason

        Guessing an event here would emit a rule wired to the wrong
        hook, which never fires and reports no error when it does not.
        """
        hook_file = tmp_path / "zz_unrelated_helper.py"
        hook_file.write_text(
            'def helper(ctx):\n    if "danger" in ctx["command"]:\n'
            '        return {"action": "block"}\n'
        )

        analysis = analyze_hook(hook_file)

        assert not analysis.convertible
        assert analysis.reason == "Could not detect hook type"

    def test_content_marker_detects_the_event_when_the_filename_does_not(
        self, tmp_path
    ):
        """
        GIVEN a hook whose filename names no event but whose body
              mentions PostToolUse
        WHEN analyze_hook runs
        THEN the content hint supplies the hook type

        Hook files are named freely; the registration marker in the
        body is the only other place the event is written down.
        """
        hook_file = tmp_path / "zz_unrelated_helper.py"
        hook_file.write_text(
            '"""Registered for PostToolUse."""\n\n'
            "def helper(ctx):\n"
            '    if "danger" in ctx["command"]:\n'
            '        return {"action": "block"}\n'
        )

        analysis = analyze_hook(hook_file)

        assert analysis.hook_type == "PostToolUse"


_COMMAND_GUARD = (
    "import re\n"
    "def hook(context):\n"
    '    if re.search(r"rm -rf", context["command"]):\n'
    '        return {"action": "block"}\n'
)
_NO_PATTERN_HOOK = "def hook(context):\n    return {}\n"


def _run_main(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    *argv: str,
) -> tuple[int, str, str]:
    """Run hook_to_hookify.main() and return (exit code, stdout, stderr)."""
    monkeypatch.setattr(sys, "argv", ["hook_to_hookify.py", *argv])
    code = hook_to_hookify_module.main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


class TestFilenameHookTypeDetection:
    """Feature: reading the event from a hook's filename."""

    @pytest.mark.parametrize(
        ("filename", "expected"),
        [
            ("pre_tool_guard.py", "PreToolUse"),
            ("PostToolAudit.py", "PostToolUse"),
            ("session_start_banner.py", "SessionStart"),
            ("stop_gate.py", "Stop"),
            ("stop_pre_tool.py", "PreToolUse"),
        ],
    )
    def test_filename_names_the_event(self, tmp_path, filename, expected):
        """
        GIVEN a hook file whose body mentions no event
        WHEN analyze_hook runs
        THEN the filename alone supplies the hook type, case-insensitively,
             and the first matching rule wins when two events are named
        """
        hook_file = tmp_path / filename
        hook_file.write_text(_COMMAND_GUARD)

        assert analyze_hook(hook_file).hook_type == expected

    def test_filename_beats_a_conflicting_content_marker(self, tmp_path):
        """
        GIVEN a Stop-named file whose body says PreToolUse
        WHEN analyze_hook runs
        THEN the filename decides, because it is checked first
        """
        hook_file = tmp_path / "stop_gate.py"
        hook_file.write_text('"""PreToolUse."""\n' + _COMMAND_GUARD)

        assert analyze_hook(hook_file).hook_type == "Stop"


class TestMainCommandLine:
    """Feature: the hook_to_hookify command line.

    A hook that is silently dropped is a guard the user thinks they
    still have, so the exit code and the stderr line are the contract.
    """

    def test_convertible_hook_prints_a_loadable_rule_and_exits_zero(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN a hook with one regex check
        WHEN main converts it to stdout
        THEN the rule hookify loads matches the hook and exit is 0
        """
        hook_file = tmp_path / "pre_tool_guard.py"
        hook_file.write_text(_COMMAND_GUARD)

        code, out, err = _run_main(monkeypatch, capsys, str(hook_file))

        frontmatter, _body = _parse_generated_rule(out[out.index("---") :])
        assert code == 0
        assert err == ""
        assert "## pre_tool_guard" in out
        assert frontmatter["event"] == "bash"
        assert frontmatter["pattern"] == "rm -rf"
        assert "Summary: 1/1 hooks convertible" in out

    def test_output_flag_writes_the_rules_file_instead_of_printing_them(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN --output
        WHEN main converts a hook
        THEN the file holds the rules and stdout only reports the write
        """
        hook_file = tmp_path / "pre_tool_guard.py"
        hook_file.write_text(_COMMAND_GUARD)
        rules_file = tmp_path / "rules.md"

        code, out, _err = _run_main(
            monkeypatch, capsys, str(hook_file), "-o", str(rules_file)
        )

        assert code == 0
        assert f"Wrote 1 rules to {rules_file}" in out
        assert "# Converted Hookify Rules" not in out
        assert "name: pre-tool-guard" in rules_file.read_text()

    def test_unconvertible_hook_is_named_on_stderr_and_exits_one(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN a hook with no extractable pattern
        WHEN main runs without --verbose
        THEN stderr names the file and the reason, and exit is 1
        """
        hook_file = tmp_path / "pre_tool_empty.py"
        hook_file.write_text(_NO_PATTERN_HOOK)

        code, out, err = _run_main(monkeypatch, capsys, str(hook_file))

        assert code == 1
        assert f"Not converted: {hook_file}: No extractable patterns found" in err
        assert "Summary: 0/1 hooks convertible" in out

    def test_unparseable_hook_is_reported_not_raised(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN a hook file with a syntax error
        WHEN main runs
        THEN the parse failure is a "Not converted" line and exit is 1
        """
        hook_file = tmp_path / "pre_tool_broken.py"
        hook_file.write_text("def hook(:\n")

        code, _out, err = _run_main(monkeypatch, capsys, str(hook_file))

        assert code == 1
        assert "Not converted:" in err
        assert "Could not parse" in err

    def test_directory_scan_skips_test_files_and_pycache_and_recurses(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN a tree with a nested hook, a test_ file and a __pycache__ file
        WHEN main scans the directory
        THEN only the real hook, including the nested one, is converted
        """
        (tmp_path / "pre_tool_top.py").write_text(_COMMAND_GUARD)
        (tmp_path / "nested").mkdir()
        (tmp_path / "nested" / "pre_tool_deep.py").write_text(_COMMAND_GUARD)
        (tmp_path / "test_pre_tool_ignored.py").write_text(_COMMAND_GUARD)
        (tmp_path / "__pycache__").mkdir()
        (tmp_path / "__pycache__" / "pre_tool_cached.py").write_text(_COMMAND_GUARD)

        code, out, _err = _run_main(monkeypatch, capsys, "--scan", str(tmp_path))

        assert code == 0
        assert "## pre_tool_top" in out
        assert "## pre_tool_deep" in out
        assert "ignored" not in out
        assert "cached" not in out
        assert "Summary: 2/2 hooks convertible" in out

    def test_a_test_file_named_directly_is_skipped(self, monkeypatch, capsys, tmp_path):
        """
        GIVEN a single file whose name starts with test_
        WHEN main is pointed at it
        THEN nothing is analyzed and exit is 1
        """
        hook_file = tmp_path / "test_pre_tool_guard.py"
        hook_file.write_text(_COMMAND_GUARD)

        code, out, _err = _run_main(monkeypatch, capsys, str(hook_file))

        assert code == 1
        assert "Summary: 0/0 hooks convertible" in out

    def test_mixed_directory_exits_zero_when_any_hook_converts(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN one convertible and one unconvertible hook
        WHEN main scans the directory
        THEN exit is 0, the summary is 1/2, and the dropped hook is named
        """
        (tmp_path / "pre_tool_guard.py").write_text(_COMMAND_GUARD)
        dropped = tmp_path / "pre_tool_empty.py"
        dropped.write_text(_NO_PATTERN_HOOK)

        code, out, err = _run_main(monkeypatch, capsys, str(tmp_path))

        assert code == 0
        assert "Summary: 1/2 hooks convertible" in out
        assert str(dropped) in err

    def test_verbose_marks_each_hook_with_its_pattern_count(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN --verbose and one good and one empty hook
        WHEN main runs
        THEN each file gets a status line with its pattern count
        """
        (tmp_path / "pre_tool_guard.py").write_text(_COMMAND_GUARD)
        (tmp_path / "pre_tool_empty.py").write_text(_NO_PATTERN_HOOK)

        _code, out, _err = _run_main(monkeypatch, capsys, "-v", str(tmp_path))

        assert "\u2713 pre_tool_guard.py: 1 patterns" in out
        assert "\u2717 pre_tool_empty.py: 0 patterns" in out

    def test_min_confidence_flag_filters_the_extracted_pattern(
        self, monkeypatch, capsys, tmp_path
    ):
        """
        GIVEN a regex pattern extracted at confidence 0.9
        WHEN main runs with --min-confidence 0.95
        THEN the pattern is dropped and the hook is not converted
        """
        hook_file = tmp_path / "pre_tool_guard.py"
        hook_file.write_text(_COMMAND_GUARD)

        code, _out, err = _run_main(
            monkeypatch, capsys, str(hook_file), "--min-confidence", "0.95"
        )

        assert code == 1
        assert "No extractable patterns found" in err


def _analyze_args(
    path: Path, *, scan: bool = False, verbose: bool = False
) -> argparse.Namespace:
    return argparse.Namespace(
        path=path,
        scan=scan,
        verbose=verbose,
        max_complexity=DEFAULT_MAX_COMPLEXITY,
        min_confidence=DEFAULT_MIN_CONFIDENCE,
    )


class TestParseAndAnalyze:
    """Tests for the _parse_and_analyze helper."""

    def test_returns_analysis_for_single_file(self, tmp_path):
        """Single hook file produces one HookAnalysis result."""
        hook = tmp_path / "pre_tool_use_guard.py"
        hook.write_text(
            "def hook(context):\n"
            '    if "rm -rf" in context.get("command", ""):\n'
            '        return {"action": "block"}\n'
        )

        results = _parse_and_analyze(_analyze_args(hook))

        assert len(results) == 1
        assert results[0].file_path == hook

    def test_skips_test_files(self, tmp_path):
        """Files whose names start with test_ are excluded from a scan."""
        (tmp_path / "pre_tool_hook.py").write_text("# hook")
        (tmp_path / "test_pre_tool_hook.py").write_text("# test")

        results = _parse_and_analyze(_analyze_args(tmp_path, scan=True))

        names = [r.file_path.name for r in results]
        assert names == ["pre_tool_hook.py"]

    def test_verbose_prints_status(self, tmp_path, capsys):
        """Verbose mode prints a status line per file."""
        hook = tmp_path / "pre_tool_use_noop.py"
        hook.write_text('x = "nothing"')

        _parse_and_analyze(_analyze_args(hook, verbose=True))

        assert hook.name in capsys.readouterr().out

    def test_quiet_prints_nothing(self, tmp_path, capsys):
        """Without --verbose the helper writes nothing to stdout."""
        hook = tmp_path / "pre_tool_use_noop.py"
        hook.write_text('x = "nothing"')

        _parse_and_analyze(_analyze_args(hook))

        assert capsys.readouterr().out == ""


class TestWriteOutput:
    """Tests for the _write_output helper."""

    def test_prints_to_stdout_when_no_output_arg(self, capsys):
        """Without --output, rule text is printed to stdout."""
        _write_output("rule content here", argparse.Namespace(output=None), 1)

        assert "rule content here" in capsys.readouterr().out

    def test_writes_to_file_when_output_set(self, tmp_path, capsys):
        """With --output, rule text goes to the file and a confirmation prints."""
        out_file = tmp_path / "rules.md"

        _write_output("# Rules\nrule body", argparse.Namespace(output=out_file), 2)

        assert out_file.read_text() == "# Rules\nrule body"
        assert f"Wrote 2 rules to {out_file}" in capsys.readouterr().out
