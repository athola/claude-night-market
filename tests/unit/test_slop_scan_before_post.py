"""The project slop-before-post hook blocks marked prose and nothing else.

The hook guards `gh` posting commands. Its cost is every false block on a
correct post, so the scenarios below weigh both sides: a marker in prose
blocks, and the same characters in code, in a read-only command, or in a
body the hook cannot read do not.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HOOK = REPO_ROOT / ".claude" / "hooks" / "slop_scan_before_post.py"
SETTINGS = REPO_ROOT / ".claude" / "settings.json"

_spec = importlib.util.spec_from_file_location("slop_scan_before_post", HOOK)
assert _spec is not None and _spec.loader is not None
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


def _run(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd)}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
    )


class TestMarkersInProseBlock:
    """Given a posting command whose body carries a marker, the hook blocks."""

    @pytest.mark.parametrize(
        ("body", "marker"),
        [
            ("Fixed the parser — it now raises.", "em dash"),
            ("The “fix” landed.", "smart quote"),
            ("input → output", "unicode arrow"),
            ("input -> output", "ASCII arrow in prose"),
            ("fast -- and correct", "double dash in prose"),
            ("tests + docs", "'+' as a conjunction"),
            ("A robust change.", "tier-1 slop word"),
        ],
    )
    def test_inline_body_marker_is_named(self, body: str, marker: str) -> None:
        command = f"gh pr comment 1 --body {json.dumps(body, ensure_ascii=False)}"
        assert marker in hook.scan_command(command, REPO_ROOT)

    def test_api_field_body_is_scanned(self) -> None:
        command = "gh api repos/o/r/issues/1/comments -f body='A seamless fix.'"
        assert hook.scan_command(command, REPO_ROOT) == ["tier-1 slop word"]

    def test_graphql_variable_under_any_name_is_scanned(self) -> None:
        command = (
            "gh api graphql -f query='mutation($b:String!){addDiscussionComment("
            'input:{discussionId:"D",body:$b}){comment{id}}}\' '
            "-f b='A robust answer.' -f id=D_kwDO"
        )
        assert hook.scan_command(command, REPO_ROOT) == ["tier-1 slop word"]

    def test_body_file_is_read(self, tmp_path: Path) -> None:
        (tmp_path / "b.md").write_text("Results — all green.\n")
        command = "gh issue create --title T --body-file b.md"
        assert hook.scan_command(command, tmp_path) == ["em dash"]

    def test_api_field_from_file_is_read(self, tmp_path: Path) -> None:
        (tmp_path / "b.md").write_text("A comprehensive pass.\n")
        command = "gh api repos/o/r/issues/1/comments -F body=@b.md"
        assert hook.scan_command(command, tmp_path) == ["tier-1 slop word"]

    def test_review_input_scans_every_line_comment(self, tmp_path: Path) -> None:
        review = {
            "event": "COMMENT",
            "body": "Clean summary.",
            "comments": [{"path": "a.py", "line": 1, "body": "Use x → y."}],
        }
        (tmp_path / "r.json").write_text(json.dumps(review))
        command = "gh api repos/o/r/pulls/1/reviews --input r.json"
        assert hook.scan_command(command, tmp_path) == ["unicode arrow"]

    def test_unreadable_body_still_catches_unicode(self) -> None:
        command = 'gh pr comment 1 --body "unbalanced — quote'
        assert hook.scan_command(command, REPO_ROOT) == ["em dash"]

    def test_block_exits_two_with_reason(self) -> None:
        result = _run("gh pr comment 1 --body 'A robust fix.'", REPO_ROOT)
        assert result.returncode == 2
        assert "tier-1 slop word" in result.stderr


class TestCorrectPostsPass:
    """Given a command with no prose marker, the hook stays out of the way."""

    def test_clean_body_passes(self) -> None:
        command = "gh pr comment 1 --body 'Fixed in abc123. Tests pass.'"
        assert hook.scan_command(command, REPO_ROOT) == []

    def test_code_span_is_not_prose(self) -> None:
        body = "Run `pytest -- -k slow` and `a -> b` maps the key."
        command = f"gh pr comment 1 --body {json.dumps(body, ensure_ascii=False)}"
        assert hook.scan_command(command, REPO_ROOT) == []

    def test_fenced_block_is_not_prose(self) -> None:
        body = "Repro:\n\n```bash\nmake test -- -x\nx = a + b\n```\n\nFixed."
        command = f"gh pr comment 1 --body {json.dumps(body, ensure_ascii=False)}"
        assert hook.scan_command(command, REPO_ROOT) == []

    def test_read_only_command_is_ignored(self) -> None:
        assert hook.scan_command("gh pr view 1 --comments", REPO_ROOT) == []

    def test_non_gh_command_is_ignored(self) -> None:
        assert hook.scan_command("echo 'a robust — thing'", REPO_ROOT) == []

    def test_stdin_body_file_passes_unscanned(self) -> None:
        command = "gh issue create --title T --body-file -"
        assert hook.scan_command(command, REPO_ROOT) == []

    def test_non_body_api_field_is_ignored(self) -> None:
        command = "gh api repos/o/r/pulls/1 -X PATCH -f title='tests + docs'"
        assert hook.scan_command(command, REPO_ROOT) == []

    def test_other_tool_exits_zero(self) -> None:
        payload = {"tool_name": "Write", "tool_input": {"content": "—"}}
        result = subprocess.run(
            [sys.executable, str(HOOK)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0

    def test_broken_payload_exits_zero(self) -> None:
        result = subprocess.run(
            [sys.executable, str(HOOK)],
            input="not json",
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0


class TestRegistration:
    """The hook only runs if project settings register it on Bash."""

    def test_settings_register_the_hook_on_bash(self) -> None:
        settings = json.loads(SETTINGS.read_text())
        entries = settings["hooks"]["PreToolUse"]
        commands = [
            h["command"]
            for e in entries
            if e.get("matcher") == "Bash"
            for h in e["hooks"]
        ]
        assert any("slop_scan_before_post.py" in c for c in commands)


class TestShortBodyFileFlag:
    """`-F` is --body-file for gh issue and pr, and a field flag for gh api."""

    def test_issue_create_short_flag_reads_the_file(self, tmp_path: Path) -> None:
        """Without this, -F posted a file the --body-file form would block."""
        body = tmp_path / "body.md"
        body.write_text("A comprehensive and robust change.\n")
        found = hook.scan_command(f"gh issue create -t x -F {body}", tmp_path)
        assert found

    def test_api_short_flag_is_still_a_field(self, tmp_path: Path) -> None:
        """For gh api, -F key=value is a typed field, not a file path."""
        assert (
            hook.extract_body("gh api repos/o/r/issues -F number=3", tmp_path) is None
        )


class TestIndentedFences:
    """A fence indented under a list item is code, as CommonMark reads it."""

    def test_list_item_code_block_is_not_scanned(self, tmp_path: Path) -> None:
        """Code inside the fence must not count as prose double dashes."""
        body = tmp_path / "body.md"
        body.write_text(
            "1. Restore the file:\n\n   ```bash\n   git checkout main -- src/app.py\n   ```\n"
        )
        assert hook.scan_command(f"gh pr comment 1 --body-file {body}", tmp_path) == []

    def test_unindented_fence_control(self, tmp_path: Path) -> None:
        """The same prose outside a fence is still caught."""
        body = tmp_path / "body.md"
        body.write_text("Restore it -- then rerun.\n")
        assert hook.scan_command(f"gh pr comment 1 --body-file {body}", tmp_path)
