"""Tests for scripts/hookify_check.py - the rules outside Claude Code.

Feature: Tool-neutral rule checks
    As a developer using any coding agent or a git hook
    I want to run hookify's rules from a command
    So that the same guard protects me without Claude Code
"""

from __future__ import annotations

import importlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = PLUGIN_ROOT / "scripts" / "hookify_check.py"
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))
hookify_check = importlib.import_module("hookify_check")
runner = importlib.import_module("core.runner")

_DENY = """---
name: unit-block-frobnicate
enabled: true
event: bash
pattern: frobnicate\\s+--hard
action: block
---

frobnicate --hard is forbidden here.
"""

_WARN_SAME_NAME = _DENY.replace("action: block", "action: warn").replace(
    "forbidden", "discouraged"
)


def _rule(project: Path, folder: str, body: str) -> None:
    rules = project / folder
    rules.mkdir(exist_ok=True)
    (rules / "hookify.unit-block-frobnicate.local.md").write_text(body)


class TestBashChecks:
    """Scenario: a shell command is checked before it runs."""

    def test_a_bundled_block_rule_blocks_with_exit_2(self, tmp_path, capsys):
        status = hookify_check.main(
            [
                "--project-dir",
                str(tmp_path),
                "bash",
                "--command",
                "git push --force origin main",
            ]
        )
        assert status == hookify_check.EXIT_BLOCK
        assert capsys.readouterr().err.strip()

    def test_a_harmless_command_passes(self, tmp_path, capsys):
        status = hookify_check.main(
            [
                "--project-dir",
                str(tmp_path),
                "--format",
                "json",
                "bash",
                "--command",
                "ls",
            ]
        )
        assert status == hookify_check.EXIT_ALLOW
        assert json.loads(capsys.readouterr().out)["decision"] == "allow"

    def test_project_rules_in_the_neutral_folder_apply(self, tmp_path, capsys):
        _rule(tmp_path, ".hookify", _DENY)
        status = hookify_check.main(
            [
                "--project-dir",
                str(tmp_path),
                "--format",
                "json",
                "bash",
                "--command",
                "frobnicate --hard ./x",
            ]
        )
        out = json.loads(capsys.readouterr().out)
        assert status == hookify_check.EXIT_BLOCK
        assert out["decision"] == "block"
        assert "forbidden" in out["message"]

    def test_the_neutral_folder_overrides_claude_by_rule_name(self, tmp_path, capsys):
        _rule(tmp_path, ".claude", _DENY)
        _rule(tmp_path, ".hookify", _WARN_SAME_NAME)
        status = hookify_check.main(
            [
                "--project-dir",
                str(tmp_path),
                "--format",
                "json",
                "bash",
                "--command",
                "frobnicate --hard ./x",
            ]
        )
        assert status == hookify_check.EXIT_ALLOW
        assert json.loads(capsys.readouterr().out)["decision"] == "warn"

    def test_claude_folder_rules_still_apply(self, tmp_path):
        _rule(tmp_path, ".claude", _DENY)
        status = hookify_check.main(
            ["--project-dir", str(tmp_path), "bash", "--command", "frobnicate --hard x"]
        )
        assert status == hookify_check.EXIT_BLOCK


class TestOtherEvents:
    """Scenario: files, prompts and transcripts are checked too."""

    def test_file_reads_the_path_by_default(self, tmp_path):
        target = tmp_path / "app.py"
        target.write_text("print('hi')\n")
        event, context = hookify_check.context_from_args(
            hookify_check.build_parser().parse_args(["file", "--path", str(target)])
        )
        assert event == "file"
        assert context["new_text"] == "print('hi')\n"
        assert context["old_text"] == ""

    def test_file_takes_new_and_old_text_files(self, tmp_path):
        new = tmp_path / "new"
        old = tmp_path / "old"
        new.write_text("after")
        old.write_text("before")
        args = hookify_check.build_parser().parse_args(
            [
                "file",
                "--path",
                "src/x.py",
                "--new-text-file",
                str(new),
                "--old-text-file",
                str(old),
            ]
        )
        _event, context = hookify_check.context_from_args(args)
        assert context == {
            "file_path": "src/x.py",
            "new_text": "after",
            "old_text": "before",
            "content": "after",
        }

    def test_prompt_and_stop(self, tmp_path):
        parser = hookify_check.build_parser()
        assert hookify_check.context_from_args(
            parser.parse_args(["prompt", "--text", "ship it"])
        ) == ("prompt", {"user_prompt": "ship it"})
        transcript = tmp_path / "t.log"
        transcript.write_bytes(b"x" * 70_000 + b"END")
        event, context = hookify_check.context_from_args(
            parser.parse_args(["stop", "--transcript", str(transcript)])
        )
        assert event == "stop"
        assert context["transcript"].endswith("END")
        assert len(context["transcript"]) == hookify_check._TRANSCRIPT_TAIL_BYTES


class TestJsonInput:
    """Scenario: an agent's hook pipes the event as JSON."""

    def test_bash_event_from_stdin(self, tmp_path, monkeypatch):
        _rule(tmp_path, ".hookify", _DENY)
        monkeypatch.setattr(
            sys,
            "stdin",
            io.StringIO('{"event": "bash", "command": "frobnicate --hard x"}'),
        )
        assert (
            hookify_check.main(["--project-dir", str(tmp_path), "--json"])
            == hookify_check.EXIT_BLOCK
        )

    def test_file_and_prompt_fields_are_filled_in(self):
        event, context = hookify_check.context_from_json(
            '{"event": "file", "file_path": "a", "content": "body"}'
        )
        assert event == "file"
        assert context["new_text"] == "body"
        assert context["old_text"] == ""
        assert hookify_check.context_from_json('{"event": "prompt", "text": "hi"}') == (
            "prompt",
            {"text": "hi", "user_prompt": "hi"},
        )

    @pytest.mark.parametrize("raw", ['["bash"]', '{"event": "teleport"}', "{bad"])
    def test_bad_json_is_a_usage_error(self, raw, monkeypatch, capsys):
        monkeypatch.setattr(sys, "stdin", io.StringIO(raw))
        assert hookify_check.main(["--json"]) == hookify_check.EXIT_USAGE
        assert "hookify_check:" in capsys.readouterr().err


class TestUsage:
    def test_no_event_prints_help(self, capsys):
        assert hookify_check.main([]) == hookify_check.EXIT_USAGE
        assert "usage" in capsys.readouterr().err

    def test_a_missing_file_is_a_usage_error(self, tmp_path, capsys):
        status = hookify_check.main(["file", "--path", str(tmp_path / "missing")])
        assert status == hookify_check.EXIT_USAGE

    def test_unreadable_rules_are_reported(self, tmp_path, capsys):
        rules = tmp_path / ".hookify"
        rules.mkdir()
        (rules / "hookify.broken.local.md").write_text("---\nevent: nope\n---\n")
        hookify_check.main(["--project-dir", str(tmp_path), "bash", "--command", "ls"])
        assert "skipped unreadable rules" in capsys.readouterr().err

    def test_runs_as_a_script(self, tmp_path):
        """A git hook calls the file directly, outside any package."""
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--project-dir",
                str(tmp_path),
                "bash",
                "--command",
                "git push --force origin main",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == hookify_check.EXIT_BLOCK


class TestRunner:
    def test_unknown_event(self, tmp_path):
        with pytest.raises(ValueError, match="Unknown event"):
            runner.evaluate("teleport", {}, tmp_path)

    def test_folders_lowest_priority_first(self, tmp_path):
        assert runner.project_rule_dirs(tmp_path) == [
            tmp_path / ".claude",
            tmp_path / ".hookify",
        ]
