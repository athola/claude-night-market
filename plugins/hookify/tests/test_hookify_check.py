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
import os
import re
import shlex
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = PLUGIN_ROOT.parents[1]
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


@pytest.fixture(autouse=True)
def _no_inherited_repository(monkeypatch):
    """A git hook exports GIT_DIR, which would win over the test's folder."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)


def _rule(project: Path, folder: str, body: str) -> None:
    rules = project / folder
    rules.mkdir(exist_ok=True)
    (rules / "hookify.unit-block-frobnicate.local.md").write_text(body)


def _bash(project: Path, command: str, *options: str) -> int:
    """Check one shell command against a project's rules."""
    return hookify_check.main(
        ["--project-dir", str(project), *options, "bash", "--command", command]
    )


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run git in *repo* with a fixed identity."""
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    return subprocess.run(
        ["git", *identity, *args],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


class TestBashChecks:
    """Scenario: a shell command is checked before it runs."""

    def test_a_bundled_block_rule_blocks_with_exit_2(self, tmp_path, capsys):
        status = _bash(tmp_path, "git push --force origin main")
        assert status == hookify_check.EXIT_BLOCK
        assert capsys.readouterr().err.strip()

    def test_a_harmless_command_passes(self, tmp_path, capsys):
        assert _bash(tmp_path, "ls", "--format", "json") == hookify_check.EXIT_ALLOW
        assert json.loads(capsys.readouterr().out) == {
            "decision": "allow",
            "message": "",
            "load_errors": [],
        }

    def test_project_rules_in_the_neutral_folder_apply(self, tmp_path, capsys):
        _rule(tmp_path, ".hookify", _DENY)
        status = _bash(tmp_path, "frobnicate --hard ./x", "--format", "json")
        out = json.loads(capsys.readouterr().out)
        assert status == hookify_check.EXIT_BLOCK
        assert out["decision"] == "block"
        assert "forbidden" in out["message"]

    def test_the_neutral_folder_overrides_claude_by_rule_name(self, tmp_path, capsys):
        _rule(tmp_path, ".claude", _DENY)
        _rule(tmp_path, ".hookify", _WARN_SAME_NAME)
        status = _bash(tmp_path, "frobnicate --hard ./x", "--format", "json")
        assert status == hookify_check.EXIT_ALLOW
        assert json.loads(capsys.readouterr().out)["decision"] == "warn"

    def test_claude_folder_rules_still_apply(self, tmp_path):
        _rule(tmp_path, ".claude", _DENY)
        assert _bash(tmp_path, "frobnicate --hard x") == hookify_check.EXIT_BLOCK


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

    @pytest.mark.parametrize(
        "event",
        [
            {"event": "bash", "cmd": "git push --force origin main"},
            {"event": "bash", "tool_input": {"command": "git push"}},
            {"event": "bash", "command": ["git", "push"]},
            {"event": "bash", "command": None},
            {"event": "file", "file_path": "a.py"},
            {"event": "file", "path": "a.py", "content": "x"},
            {"event": "file", "file_path": "a.py", "new_text": "x", "old_text": 1},
            {"event": "prompt", "prompt": "hi"},
            {"event": "stop", "transcript_path": "t.log"},
        ],
        ids=json.dumps,
    )
    def test_a_missing_or_mistyped_field_is_a_usage_error(
        self, event, monkeypatch, capsys
    ):
        """A field no rule can read would otherwise pass as `allow`."""
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event)))
        assert hookify_check.main(["--json"]) == hookify_check.EXIT_USAGE
        assert f"a {event['event']} event needs" in capsys.readouterr().err

    def test_an_empty_field_is_a_field(self):
        """Truncating a file writes an empty string."""
        _event, context = hookify_check.context_from_json(
            '{"event": "file", "file_path": "a", "new_text": ""}'
        )
        assert context["new_text"] == context["content"] == ""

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
    @pytest.mark.parametrize(
        "argv",
        [["bash"], ["teleport"], ["--format", "xml", "bash", "--command", "ls"]],
        ids=["missing-option", "unknown-event", "bad-choice"],
    )
    def test_a_bad_command_line_does_not_look_like_a_block(self, argv, capsys):
        with pytest.raises(SystemExit) as exit_info:
            hookify_check.main(argv)
        assert exit_info.value.code == hookify_check.EXIT_USAGE
        assert "usage" in capsys.readouterr().err

    def test_a_missing_project_folder_is_a_usage_error(self, tmp_path, capsys):
        with pytest.raises(SystemExit) as exit_info:
            _bash(tmp_path / "missing", "ls")
        assert exit_info.value.code == hookify_check.EXIT_USAGE
        assert "not a directory" in capsys.readouterr().err

    def test_a_subdirectory_uses_the_rules_of_its_repository(
        self, tmp_path, monkeypatch
    ):
        _git(tmp_path, "init", "-q")
        _rule(tmp_path, ".hookify", _DENY)
        nested = tmp_path / "src" / "deep"
        nested.mkdir(parents=True)
        monkeypatch.chdir(nested)
        argv = ["bash", "--command", "frobnicate --hard x"]
        assert hookify_check.main(argv) == hookify_check.EXIT_BLOCK

    @pytest.mark.parametrize("path", [None, ""], ids=["no-repository", "no-git"])
    def test_outside_a_repository_the_current_folder_is_the_project(
        self, tmp_path, monkeypatch, path
    ):
        _rule(tmp_path, ".hookify", _DENY)
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
        if path is not None:
            monkeypatch.setenv("PATH", path)
        argv = ["bash", "--command", "frobnicate --hard x"]
        assert hookify_check.main(argv) == hookify_check.EXIT_BLOCK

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
        _bash(tmp_path, "ls", "--format", "json")
        printed = capsys.readouterr()
        assert "skipped unreadable rules" in printed.err
        (error,) = json.loads(printed.out)["load_errors"]
        assert "hookify.broken.local.md" in error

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


def _readme() -> str:
    return (PLUGIN_ROOT / "README.md").read_text(encoding="utf-8")


def _recipe(text: str) -> str:
    """The pre-commit hook a document shows, from `#!` to its closing `done`."""
    (recipe,) = re.findall(r"^( *#!/usr/bin/env bash\n.*?^ *done)$", text, re.M | re.S)
    return textwrap.dedent(recipe) + "\n"


class TestPreCommitRecipe:
    """Scenario: a project pastes the documented recipe into its git hook."""

    # Spelled in two parts: the live rule refuses a file that holds the call.
    BAD = "x = ev" + "al(y)\n"
    LONG = "".join(f"line_{n} = {n}\n" for n in range(40))

    @pytest.fixture
    def repo(self, tmp_path: Path) -> Path:
        """A repository whose pre-commit hook is the recipe, with one commit."""
        repo = tmp_path / "repo"
        repo.mkdir()
        _git(repo, "init", "-q")
        (repo / "plugins").symlink_to(REPO_ROOT / "plugins")
        (repo / "old.py").write_text(self.LONG)
        (repo / "link.py").symlink_to("old.py")
        _git(repo, "add", "old.py", "link.py")
        assert _git(repo, "commit", "-qm", "base").returncode == 0
        hook = repo / ".git" / "hooks" / "pre-commit"
        hook.write_text(_recipe(_readme()))
        hook.chmod(0o755)
        return repo

    def _commit(self, repo: Path) -> str:
        """Commit the index: "" when it went in, or what the hook printed."""
        done = _git(repo, "commit", "-qm", "change")
        return done.stderr or "failed in silence" if done.returncode else ""

    def test_the_docstring_and_the_readme_show_one_recipe(self):
        assert _recipe(hookify_check.__doc__) == _recipe(_readme())

    def test_the_staged_content_is_checked_and_not_the_working_copy(self, repo):
        (repo / "app.py").write_text(self.BAD)
        _git(repo, "add", "app.py")
        (repo / "app.py").write_text("x = 1\n")
        assert "[BLOCKED]" in self._commit(repo)

    def test_a_clean_index_passes_whatever_the_working_copy_holds(self, repo):
        (repo / "app.py").write_text("x = 1\n")
        _git(repo, "add", "app.py")
        (repo / "app.py").write_text(self.BAD)
        assert self._commit(repo) == ""

    @pytest.mark.parametrize("name", ["two words.py", "-dash.py", "1:colon.py"])
    def test_an_awkward_name_is_checked(self, repo, name):
        (repo / name).write_text("x = 1\n")
        _git(repo, "add", "--", name)
        assert self._commit(repo) == ""
        (repo / name).write_text(self.BAD)
        _git(repo, "add", "--", name)
        assert "[BLOCKED]" in self._commit(repo)

    def test_a_renamed_and_edited_file_is_checked(self, repo):
        _git(repo, "mv", "old.py", "new.py")
        (repo / "new.py").write_text(self.LONG + self.BAD)
        _git(repo, "add", "new.py")
        assert "[BLOCKED]" in self._commit(repo)

    def test_a_link_replaced_by_a_file_is_checked(self, repo):
        (repo / "link.py").unlink()
        (repo / "link.py").write_text(self.BAD)
        _git(repo, "add", "link.py")
        assert "[BLOCKED]" in self._commit(repo)

    def test_a_bad_file_among_good_ones_blocks(self, repo):
        for name, text in (("a.py", "x = 1\n"), ("b.py", self.BAD), ("c.py", "")):
            (repo / name).write_text(text)
        _git(repo, "add", "a.py", "b.py", "c.py")
        assert "[BLOCKED]" in self._commit(repo)

    def test_a_deletion_and_a_submodule_pass(self, repo):
        head = _git(repo, "rev-parse", "HEAD").stdout.strip()
        _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head},sub")
        _git(repo, "rm", "-q", "link.py")
        assert self._commit(repo) == ""


class TestDocumentedExamples:
    """Scenario: a reader runs an example to see a rule fire."""

    @pytest.mark.parametrize("event", ["bash", "prompt", "json"])
    @pytest.mark.parametrize("source", ["readme", "docstring"])
    def test_an_example_fires(self, source, event, tmp_path, monkeypatch, capsys):
        text = _readme() if source == "readme" else hookify_check.__doc__
        text = text.replace("\\\n", " ")
        if event == "json":
            (raw,) = re.findall(r"echo '(\{.*?\})' \|", text)
            monkeypatch.setattr(sys, "stdin", io.StringIO(raw))
            argv = ["--json"]
        else:
            (line,) = re.findall(rf"hookify_check\.py ({event} .*)", text)
            argv = shlex.split(line)
        hookify_check.main(["--project-dir", str(tmp_path), "--format", "json", *argv])
        assert json.loads(capsys.readouterr().out)["decision"] != "allow"


class TestRunner:
    def test_unknown_event(self, tmp_path):
        with pytest.raises(ValueError, match="Unknown event"):
            runner.evaluate("teleport", {}, tmp_path)

    def test_folders_lowest_priority_first(self, tmp_path):
        assert runner.project_rule_dirs(tmp_path) == [
            tmp_path / ".claude",
            tmp_path / ".hookify",
        ]
