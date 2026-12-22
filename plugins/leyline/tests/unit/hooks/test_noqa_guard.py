"""Tests for the lint_suppression_guard PreToolUse hook.

Feature: Block inline lint suppression directives

As a codebase maintainer
I want to prevent inline lint suppression comments from being added
So that suppressions are configured in project config files
(pyproject.toml, .eslintrc, Cargo.toml) rather than hidden inline.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Load the hook module dynamically
_HOOK_PATH = Path(__file__).parents[3] / "hooks" / "noqa_guard.py"
_spec = importlib.util.spec_from_file_location("noqa_guard", _HOOK_PATH)
assert _spec is not None
assert _spec.loader is not None
_mod = importlib.util.module_from_spec(_spec)
sys.modules["noqa_guard"] = _mod
_spec.loader.exec_module(_mod)

# Built by concatenation, so this file adds no suppression of its own.
_NOQA = "#" + " noqa: S101"


def _hits(text: str) -> list[str]:
    """Every suppression in *text*, since an empty old text excuses none."""
    return _mod.added_suppressions(text, "")


class TestPythonSuppressions:
    """Detect Python-specific lint suppression patterns."""

    @pytest.mark.unit
    def test_detects_bare_noqa(self) -> None:
        """Scenario: bare # noqa is detected."""
        hits = _hits("x = 1  # noqa\n")
        assert len(hits) == 1
        assert "noqa" in hits[0].lower()

    @pytest.mark.unit
    def test_detects_noqa_with_codes(self) -> None:
        """Scenario: # noqa: E501 is detected."""
        hits = _hits("long_line = 1  # noqa: E501, S101\n")
        assert len(hits) == 1

    @pytest.mark.unit
    def test_detects_type_ignore(self) -> None:
        """Scenario: # type: ignore is detected."""
        hits = _hits('x: int = "bad"  # type: ignore\n')
        assert len(hits) == 1
        assert "type: ignore" in hits[0].lower()

    @pytest.mark.unit
    def test_detects_type_ignore_with_codes(self) -> None:
        """Scenario: # type: ignore[assignment] is detected."""
        hits = _hits('x: int = "bad"  # type: ignore[assignment]\n')
        assert len(hits) == 1

    @pytest.mark.unit
    def test_detects_pylint_disable(self) -> None:
        """Scenario: # pylint: disable is detected."""
        hits = _hits("x = 1  # pylint: disable=C0114\n")
        assert len(hits) == 1
        assert "pylint" in hits[0].lower()


class TestRustSuppressions:
    """Detect Rust-specific lint suppression patterns."""

    @pytest.mark.unit
    def test_detects_allow_attribute(self) -> None:
        """Scenario: #[allow(unused)] is detected."""
        hits = _hits("#[allow(unused_variables)]\nlet x = 1;\n")
        assert len(hits) == 1
        assert "allow" in hits[0].lower()

    @pytest.mark.unit
    def test_detects_clippy_allow(self) -> None:
        """Scenario: #[allow(clippy::...)] is detected."""
        hits = _hits("#[allow(clippy::needless_return)]\n")
        assert len(hits) == 1


class TestJavaScriptSuppressions:
    """Detect JavaScript/TypeScript lint suppression patterns."""

    @pytest.mark.unit
    def test_detects_eslint_disable_next_line(self) -> None:
        """Scenario: // eslint-disable-next-line is detected."""
        hits = _hits("// eslint-disable-next-line no-console\nconsole.log(x);\n")
        assert len(hits) == 1
        assert "eslint" in hits[0].lower()

    @pytest.mark.unit
    def test_detects_eslint_disable_line(self) -> None:
        """Scenario: inline eslint-disable comment is detected."""
        hits = _hits("console.log(x); // eslint-disable-line no-console\n")
        assert len(hits) == 1

    @pytest.mark.unit
    def test_detects_ts_ignore(self) -> None:
        """Scenario: @ts-ignore is detected."""
        hits = _hits("// @ts-ignore\nconst x: number = 'bad';\n")
        assert len(hits) == 1

    @pytest.mark.unit
    def test_detects_ts_expect_error(self) -> None:
        """Scenario: @ts-expect-error is detected."""
        hits = _hits("// @ts-expect-error\nconst x: number = 'bad';\n")
        assert len(hits) == 1


class TestGoSuppressions:
    """Detect Go lint suppression patterns."""

    @pytest.mark.unit
    def test_detects_nolint(self) -> None:
        """Scenario: //nolint is detected."""
        hits = _hits("func main() {} //nolint:errcheck\n")
        assert len(hits) == 1
        assert "nolint" in hits[0].lower()


class TestCleanCode:
    """Verify that clean code passes without false positives."""

    @pytest.mark.unit
    def test_clean_python_passes(self) -> None:
        """Scenario: normal Python code passes."""
        code = "x = 1\ny = 2\nz = x + y\n"
        hits = _hits(code)
        assert hits == []

    @pytest.mark.unit
    def test_clean_rust_passes(self) -> None:
        """Scenario: normal Rust code passes."""
        code = "fn main() {\n    let x = 1;\n}\n"
        hits = _hits(code)
        assert hits == []

    @pytest.mark.unit
    def test_clean_js_passes(self) -> None:
        """Scenario: normal JavaScript code passes."""
        code = "const x = 1;\nfunction foo() { return x; }\n"
        hits = _hits(code)
        assert hits == []

    @pytest.mark.unit
    def test_multiple_suppressions(self) -> None:
        """Scenario: multiple different suppressions are all found."""
        code = 'a = 1  # noqa: E501\nb = 2\nc: int = "x"  # type: ignore\n'
        hits = _hits(code)
        assert len(hits) == 2


class TestHookIntegration:
    """Integration tests running the hook as a subprocess."""

    @pytest.mark.unit
    def test_blocks_edit_with_noqa(self) -> None:
        """Scenario: Edit with noqa is blocked."""
        env = {
            **os.environ,
            "CLAUDE_TOOL_NAME": "Edit",
            "CLAUDE_TOOL_INPUT": json.dumps(
                {
                    "file_path": "/tmp/test.py",  # noqa: S108 - payload text only, never opened
                    "old_string": "x = 1",
                    "new_string": "x = 1  # noqa: E501",
                }
            ),
        }
        result = subprocess.run(
            [sys.executable, str(_HOOK_PATH)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["hookSpecificOutput"]["permissionDecision"] == "deny"

    @pytest.mark.unit
    def test_blocks_edit_with_type_ignore(self) -> None:
        """Scenario: Edit with type: ignore is blocked."""
        env = {
            **os.environ,
            "CLAUDE_TOOL_NAME": "Edit",
            "CLAUDE_TOOL_INPUT": json.dumps(
                {
                    "file_path": "/tmp/test.py",  # noqa: S108 - payload text only, never opened
                    "old_string": "x = 1",
                    "new_string": 'x: int = "bad"  # type: ignore',
                }
            ),
        }
        result = subprocess.run(
            [sys.executable, str(_HOOK_PATH)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["hookSpecificOutput"]["permissionDecision"] == "deny"

    @pytest.mark.unit
    def test_allows_clean_edit(self) -> None:
        """Scenario: clean Edit passes."""
        env = {
            **os.environ,
            "CLAUDE_TOOL_NAME": "Edit",
            "CLAUDE_TOOL_INPUT": json.dumps(
                {
                    "file_path": "/tmp/test.py",  # noqa: S108 - payload text only, never opened
                    "old_string": "x = 1",
                    "new_string": "x = 2",
                }
            ),
        }
        result = subprocess.run(
            [sys.executable, str(_HOOK_PATH)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output == {}

    @pytest.mark.unit
    def test_blocks_write_with_suppression(self) -> None:
        """Scenario: Write with lint suppression is blocked."""
        env = {
            **os.environ,
            "CLAUDE_TOOL_NAME": "Write",
            "CLAUDE_TOOL_INPUT": json.dumps(
                {
                    "file_path": "/tmp/test.py",  # noqa: S108 - payload text only, never opened
                    "content": "import os  # noqa: F401\nx = 1\n",
                }
            ),
        }
        result = subprocess.run(
            [sys.executable, str(_HOOK_PATH)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output["hookSpecificOutput"]["permissionDecision"] == "deny"

    @pytest.mark.unit
    def test_ignores_non_edit_write_tools(self) -> None:
        """Scenario: non-Edit/Write tools pass through."""
        env = {
            **os.environ,
            "CLAUDE_TOOL_NAME": "Bash",
            "CLAUDE_TOOL_INPUT": json.dumps(
                {
                    "command": "echo '# noqa'",
                }
            ),
        }
        result = subprocess.run(
            [sys.executable, str(_HOOK_PATH)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output == {}

    @pytest.mark.unit
    def test_crash_proof_on_bad_input(self) -> None:
        """Scenario: malformed input fails open."""
        env = {
            **os.environ,
            "CLAUDE_TOOL_NAME": "Edit",
            "CLAUDE_TOOL_INPUT": "not-valid-json{{{",
        }
        result = subprocess.run(
            [sys.executable, str(_HOOK_PATH)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        assert result.returncode == 0
        output = json.loads(result.stdout)
        assert output == {}


class TestCoerceToolInput:
    """tool_input arrives parsed on stdin or as a JSON string from env."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            pytest.param({"content": "x"}, {"content": "x"}, id="dict"),
            pytest.param('{"content": "x"}', {"content": "x"}, id="json-object"),
            pytest.param("[1, 2]", {}, id="json-array"),
            pytest.param("not json{", {}, id="malformed-json"),
            pytest.param(None, {}, id="null"),
            pytest.param(["content"], {}, id="list"),
        ],
    )
    def test_anything_but_an_object_becomes_empty(
        self, raw: object, expected: dict
    ) -> None:
        assert _mod._coerce_tool_input(raw) == expected


class TestFileLevelAndOtherToolSuppressions:
    """A file-level directive hides more than a line-level one does."""

    @pytest.mark.parametrize(
        "line",
        [
            "# ruff: noqa",
            "# ruff: noqa: E501",
            "# flake8: noqa",
            "#![allow(dead_code)]",
            "x = f()  # pyright: ignore",
            "/* eslint-disable */",
        ],
    )
    def test_directive_is_detected(self, line: str) -> None:
        """Each of these silenced a linter and passed the guard."""
        assert _hits(line), line

    def test_prose_mentioning_ruff_is_not_a_directive(self) -> None:
        """Only the comment form counts."""
        assert not _hits("Run ruff before committing.")


class TestEditOnAlreadySuppressedLine:
    """Changing code on a line that already carries a suppression adds none."""

    def test_signature_change_keeps_existing_noqa(self) -> None:
        old = "def main() -> None:  # noqa: PLR0911"
        new = "def main(argv: list[str]) -> None:  # noqa: PLR0911"
        assert _mod.added_suppressions(new, old) == []

    def test_widening_the_directive_is_still_refused(self) -> None:
        old = "x = f()  # noqa: E501"
        new = "x = f()  # noqa: E501, F401"
        assert len(_mod.added_suppressions(new, old)) == 1

    def test_second_copy_of_the_same_directive_is_refused(self) -> None:
        old = "a = 1  # noqa: E501"
        new = "a = 1  # noqa: E501\nb = 2  # noqa: E501"
        assert len(_mod.added_suppressions(new, old)) == 1

    def test_marker_inserted_before_existing_directive_is_refused(self) -> None:
        old = "x = f()  # noqa: E501"
        new = "x = f()  # type: ignore  # noqa: E501"
        assert len(_mod.added_suppressions(new, old)) == 1

    def test_moving_a_directive_onto_other_code_is_refused(self) -> None:
        old = "a = long_call()  # noqa: E501\nb = other_call()"
        new = "a = long_call()\nb = other_call()  # noqa: E501"
        assert len(_mod.added_suppressions(new, old)) == 1

    def test_reordering_unchanged_suppressed_lines_is_allowed(self) -> None:
        old = "import b  # noqa: F401\nimport a  # noqa: F401"
        new = "import a  # noqa: F401\nimport b  # noqa: F401"
        assert _mod.added_suppressions(new, old) == []

    def test_large_rewrite_finishes_inside_the_hook_timeout(self) -> None:
        """The hook has 3 s; a quadratic diff of a 10k-line Write took minutes."""
        import time

        old = "\n".join("" if i % 3 == 0 else f"x{i} = {i * 7}" for i in range(10000))
        new = "\n".join("" if i % 3 == 0 else f"y{i} = {i * 11}" for i in range(10000))
        started = time.perf_counter()
        hits = _mod.added_suppressions(new + "\nz = 1  # noqa: E501", old)
        assert time.perf_counter() - started < 1.0
        assert len(hits) == 1

    def test_relocation_to_the_end_of_the_text_is_refused(self) -> None:
        """An empty neighbor at end of text is not an anchor."""
        old = "x = 1\na = f()  # noqa: E501"
        new = "x = 1\na = f()\nb = g()  # noqa: E501"
        assert len(_mod.added_suppressions(new, old)) == 1

    def test_second_copy_with_the_same_line_below_is_refused(self) -> None:
        """The copy has a neighbor to anchor on, so only the cap refuses it."""
        old = f"a = f()  {_NOQA}\nb = 2"
        new = f"a = f()  {_NOQA}\ny = g()  {_NOQA}\nb = 2"
        assert len(_mod.added_suppressions(new, old)) == 1

    @pytest.mark.parametrize(
        ("old", "new"),
        [
            (
                f"a = 1\nx = 1  {_NOQA}\nb = 2",
                f"a = 1\nevil()  {_NOQA}\nx = 1\nb = 2",
            ),
            (
                f"a = 1\nx = 1  {_NOQA}\nb = 2",
                f"a = 1\nx = 1\nevil()  {_NOQA}\nb = 2",
            ),
            (
                f"x = 1  {_NOQA}\nb = 2",
                f"evil()  {_NOQA}\nx = 1",
            ),
        ],
        ids=["new-line-above", "new-line-below", "same-position-in-the-change"],
    )
    def test_moving_a_directive_onto_a_new_adjacent_line_is_refused(
        self, old: str, new: str
    ) -> None:
        """The suppressed code is still there, bare, so this is a move."""
        hits = _mod.added_suppressions(new, old)
        assert len(hits) == 1
        assert "evil()" in hits[0]

    @pytest.mark.parametrize(
        ("old", "new"),
        [
            (
                f"a = 1\nx = 1  {_NOQA}\nb = 2",
                f"a = 1\nx = call(1)  {_NOQA}\ny = 0\nb = 2",
            ),
            (
                f"x = 1\na = 1\nx = 1  {_NOQA}\nb = 2",
                f"x = 1\na = 1\nx = 2  {_NOQA}\nc = 3\nb = 2",
            ),
            (
                f"a = 1\nx = 1  {_NOQA}\nb = 2",
                f"b = 2\na = 1\nx = 1  {_NOQA}",
            ),
        ],
        ids=["edited-with-a-line-added", "same-code-bare-elsewhere", "reordered"],
    )
    def test_editing_or_reordering_a_suppressed_line_is_allowed(
        self, old: str, new: str
    ) -> None:
        assert _mod.added_suppressions(new, old) == []

    def test_many_suppressed_lines_stay_linear(self) -> None:
        """Neighbor lookup must not rescan the text for every suppressed line."""
        import time

        old = "\n".join(f"v{i} = {i}  # noqa: E501" for i in range(10000))
        new = "\n".join(f"w{i} = {i}  # noqa: E501" for i in range(10000))
        started = time.perf_counter()
        _mod.added_suppressions(new, old)
        assert time.perf_counter() - started < 1.0
