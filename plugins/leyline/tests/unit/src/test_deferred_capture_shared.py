# ruff: noqa: D101,D102,E402,PLR2004,PLC0415,S108,S603
"""Tests for the shared leyline deferred_capture module.

Tests validate helpers, body template, dry-run, argument parsing,
and the run_capture entry point per the deferred-capture contract.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

_SRC = Path(__file__).resolve().parents[3] / "src"
sys.path.insert(0, str(_SRC))

from leyline.deferred_capture import (
    PluginConfig,
    build_body,
    build_labels,
    build_title,
    create_issue,
    ensure_label,
    find_duplicate,
    get_session_id,
    run_capture,
)

# A minimal config for tests that need one
_TEST_CONFIG = PluginConfig(
    plugin_name="test",
    label_colors={
        "deferred": "#7B61FF",
        "brainstorm": "#1D76DB",
        "war-room": "#B60205",
        "review": "#0E8A16",
        "regression": "#D73A4A",
    },
    source_help="Origin skill",
)

SCRIPT = Path(__file__).resolve().parents[3] / "src" / "leyline"


def _run_via_wrapper(*args: str) -> subprocess.CompletedProcess:
    """Run sanctum wrapper (which delegates to the shared module)."""
    wrapper = (
        Path(__file__).resolve().parents[4]
        / "sanctum"
        / "scripts"
        / "deferred_capture.py"
    )
    return subprocess.run(
        [sys.executable, str(wrapper), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestDryRun:
    """Feature: --dry-run prints JSON without creating a GitHub issue."""

    def test_dry_run_outputs_valid_json(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "My feature idea",
            "--source",
            "brainstorm",
            "--context",
            "Came up during session but out of scope",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["status"] == "dry_run"

    def test_dry_run_includes_all_fields(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "Another idea",
            "--source",
            "war-room",
            "--context",
            "Discussed but deferred for scope reasons",
            "--session-id",
            "test-session-42",
            "--artifact-path",
            "/tmp/notes.md",
            "--captured-by",
            "safety-net",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["source"] == "war-room"
        assert data["session_id"] == "test-session-42"
        assert "body" in data

    def test_dry_run_with_extra_labels(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "Label test",
            "--source",
            "review",
            "--context",
            "Testing label merge",
            "--labels",
            "needs-design,blocked",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        labels = data["labels"]
        assert "deferred" in labels
        assert "review" in labels
        assert "needs-design" in labels
        assert "blocked" in labels


class TestArgParsing:
    """Feature: Argument parsing follows the contract CLI interface."""

    def test_missing_required_args_fails(self) -> None:
        result = _run_via_wrapper(
            "--source",
            "review",
            "--context",
            "Some context",
        )
        assert result.returncode != 0

    def test_title_gets_deferred_prefix(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "My feature",
            "--source",
            "brainstorm",
            "--context",
            "Out of scope for now",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["title"] == "[Deferred] My feature"

    def test_title_not_double_prefixed(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "[Deferred] Already prefixed",
            "--source",
            "brainstorm",
            "--context",
            "Pre-prefixed",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["title"] == "[Deferred] Already prefixed"

    def test_session_id_defaults_to_env_or_timestamp(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "Session id test",
            "--source",
            "regression",
            "--context",
            "Testing default session id",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        data = json.loads(result.stdout)
        assert data["session_id"] != ""


class TestBodyTemplate:
    """Feature: Issue body follows the leyline contract template."""

    def test_body_contains_required_sections(self) -> None:
        result = _run_via_wrapper(
            "--title",
            "Body template test",
            "--source",
            "brainstorm",
            "--context",
            "Testing body structure",
            "--dry-run",
        )
        assert result.returncode == 0, result.stderr
        body = json.loads(result.stdout)["body"]
        assert "## Deferred Item" in body
        assert "**Source:**" in body
        assert "### Context" in body
        assert "### Next Steps" in body


# -------------------------------------------------------------------
# Unit tests for helper functions (no subprocess overhead)
# -------------------------------------------------------------------


class TestBuildTitle:
    def test_plain_title_gets_prefix(self) -> None:
        assert build_title("Add OAuth") == "[Deferred] Add OAuth"

    def test_already_prefixed_title_unchanged(self) -> None:
        assert build_title("[Deferred] Add OAuth") == "[Deferred] Add OAuth"

    def test_empty_title(self) -> None:
        assert build_title("") == "[Deferred] "


class TestBuildLabels:
    def test_base_labels_include_deferred_and_source(self) -> None:
        assert build_labels("war-room", []) == ["deferred", "war-room"]

    def test_extras_are_appended(self) -> None:
        labels = build_labels("brainstorm", ["blocked", "needs-design"])
        assert "deferred" in labels
        assert "brainstorm" in labels
        assert "blocked" in labels

    def test_duplicate_labels_are_deduped(self) -> None:
        labels = build_labels("review", ["review", "deferred"])
        assert labels.count("review") == 1
        assert labels.count("deferred") == 1

    def test_whitespace_labels_are_stripped(self) -> None:
        labels = build_labels("review", ["  blocked  ", "", "  "])
        assert "blocked" in labels
        assert "" not in labels


class TestGetSessionId:
    def test_explicit_id_takes_precedence(self) -> None:
        assert get_session_id("my-session-42") == "my-session-42"

    def test_reads_the_session_id_claude_code_sets(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Claude Code exports CLAUDE_CODE_SESSION_ID to Bash, never the old name."""
        monkeypatch.delenv("CLAUDE_SESSION_ID", raising=False)
        monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "cc-7")
        assert get_session_id(None) == "cc-7"

    def test_env_var_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        # Cleared: a run inside Claude Code inherits the real session id.
        monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
        monkeypatch.setenv("CLAUDE_SESSION_ID", "env-99")
        assert get_session_id(None) == "env-99"

    def test_timestamp_fallback(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
        monkeypatch.delenv("CLAUDE_SESSION_ID", raising=False)
        sid = get_session_id(None)
        assert len(sid) == 15
        assert "-" in sid


class TestBuildBody:
    def test_body_includes_all_sections(self) -> None:
        with patch(
            "leyline.deferred_capture.get_current_branch",
            return_value="test-branch",
        ):
            body = build_body(
                source="war-room",
                session_id="s-123",
                context="Test context",
                artifact_path="/tmp/artifact.md",
                captured_by="explicit",
            )
        assert "## Deferred Item" in body
        assert "**Source:** war-room" in body
        assert "session s-123" in body
        assert "test-branch" in body
        assert "/tmp/artifact.md" in body

    def test_body_uses_na_when_no_artifact(self) -> None:
        with patch(
            "leyline.deferred_capture.get_current_branch",
            return_value="main",
        ):
            body = build_body(
                source="brainstorm",
                session_id="s-1",
                context="No artifact",
                artifact_path=None,
                captured_by="safety-net",
            )
        assert "N/A" in body


class TestFindDuplicate:
    def test_returns_matching_issue(self) -> None:
        gh_output = json.dumps(
            [{"number": 42, "title": "[Deferred] Add OAuth", "url": "u"}]
        )
        mock = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=gh_output, stderr=""
        )
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            dupe = find_duplicate("Add OAuth")
        assert dupe is not None
        assert dupe["number"] == 42

    def test_returns_none_when_no_match(self) -> None:
        gh_output = json.dumps([{"number": 1, "title": "[Deferred] Other", "url": "u"}])
        mock = subprocess.CompletedProcess(
            args=[], returncode=0, stdout=gh_output, stderr=""
        )
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            assert find_duplicate("Add OAuth") is None

    def test_raises_on_gh_failure(self) -> None:
        mock = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="error"
        )
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            with pytest.raises(RuntimeError, match="error"):
                find_duplicate("Add OAuth")

    def test_raises_on_non_json_output(self) -> None:
        mock = subprocess.CompletedProcess(
            args=[], returncode=0, stdout="<html>rate limited</html>", stderr=""
        )
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            with pytest.raises(RuntimeError, match="non-JSON"):
                find_duplicate("Add OAuth")


def _completed(
    returncode: int = 0, stdout: str = "", stderr: str = ""
) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(
        args=[], returncode=returncode, stdout=stdout, stderr=stderr
    )


class _FakeGh:
    """Stand-in for subprocess.run that answers git and gh by subcommand.

    ``responses`` maps "issue list", "issue create" or "label create" to a
    CompletedProcess or an exception to raise. Every call is recorded.
    """

    def __init__(self, responses: dict[str, object]) -> None:
        self.responses = responses
        self.calls: list[str] = []

    def __call__(self, cmd: list[str], **_kwargs: object) -> object:
        if cmd[0] == "git":
            return _completed(stdout="main\n")
        key = f"{cmd[1]} {cmd[2]}"
        self.calls.append(key)
        response = self.responses.get(key, _completed())
        if isinstance(response, BaseException):
            raise response
        return response


_LIVE_ARGV = ["--title", "Add OAuth", "--source", "review", "--context", "C"]


def _run_live(fake: _FakeGh, capsys: pytest.CaptureFixture[str]) -> tuple[int, dict]:
    with patch("leyline.deferred_capture.subprocess.run", side_effect=fake):
        rc = run_capture(_TEST_CONFIG, _LIVE_ARGV)
    last_line = capsys.readouterr().out.strip().splitlines()[-1]
    return rc, json.loads(last_line)


class TestPublishIssue:
    """Feature: a capture files an issue only after a lookup that succeeded."""

    def test_failed_duplicate_lookup_reports_error_and_files_nothing(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = _FakeGh({"issue list": _completed(returncode=1, stderr="HTTP 502")})
        rc, output = _run_live(fake, capsys)
        assert rc == 1
        assert output == {"status": "error", "message": "HTTP 502"}
        assert "issue create" not in fake.calls

    def test_non_json_duplicate_lookup_files_nothing(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = _FakeGh({"issue list": _completed(stdout="not json")})
        rc, output = _run_live(fake, capsys)
        assert rc == 1
        assert output["status"] == "error"
        assert "non-JSON" in output["message"]
        assert "issue create" not in fake.calls

    def test_missing_gh_binary_reports_cli_not_found(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        missing = FileNotFoundError("gh")
        fake = _FakeGh(
            {"label create": missing, "issue list": missing, "issue create": missing}
        )
        rc, output = _run_live(fake, capsys)
        assert rc == 1
        assert output == {"status": "error", "message": "gh CLI not found"}
        assert "issue create" not in fake.calls

    def test_lookup_timeout_reports_timed_out(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = _FakeGh({"issue list": subprocess.TimeoutExpired("gh", 30)})
        rc, output = _run_live(fake, capsys)
        assert rc == 1
        assert output == {"status": "error", "message": "gh CLI timed out"}
        assert "issue create" not in fake.calls

    def test_existing_issue_is_reported_as_duplicate_not_created(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        existing = [{"number": 7, "title": "[Deferred] add oauth", "url": "u7"}]
        fake = _FakeGh({"issue list": _completed(stdout=json.dumps(existing))})
        rc, output = _run_live(fake, capsys)
        assert rc == 0
        assert output == {"status": "duplicate", "existing_url": "u7", "number": 7}
        assert "issue create" not in fake.calls

    def test_new_issue_is_created_and_reported(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        url = "https://github.com/o/r/issues/12"
        fake = _FakeGh(
            {
                "issue list": _completed(stdout="[]"),
                "issue create": _completed(stdout=url + "\n"),
            }
        )
        rc, output = _run_live(fake, capsys)
        assert rc == 0
        assert output == {"status": "created", "issue_url": url, "number": 12}

    def test_failed_issue_creation_reports_error(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        fake = _FakeGh(
            {
                "issue list": _completed(stdout="[]"),
                "issue create": _completed(returncode=1, stderr="label not found"),
            }
        )
        rc, output = _run_live(fake, capsys)
        assert rc == 1
        assert output == {"status": "error", "message": "label not found"}


class TestEnsureLabel:
    """Feature: label creation failures are logged, never raised."""

    def test_existing_label_is_silent(self, capsys: pytest.CaptureFixture[str]) -> None:
        mock = _completed(returncode=1, stderr="label already exists")
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            ensure_label("deferred", "#7B61FF")
        assert capsys.readouterr().err == ""

    def test_other_gh_failure_is_logged_to_stderr(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        mock = _completed(returncode=1, stderr="HTTP 403")
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            ensure_label("deferred", "#7B61FF")
        assert "ensure_label(deferred): HTTP 403" in capsys.readouterr().err

    def test_gh_timeout_is_logged_to_stderr(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        with patch(
            "leyline.deferred_capture.subprocess.run",
            side_effect=subprocess.TimeoutExpired("gh", 15),
        ):
            ensure_label("deferred", "#7B61FF")
        assert "ensure_label(deferred)" in capsys.readouterr().err


class TestRunCaptureWithEnrichment:
    """Feature: run_capture applies plugin-specific context enrichment."""

    def test_enrich_context_is_called(self, capsys: pytest.CaptureFixture[str]) -> None:
        def _enrich(source: str, ctx: str) -> str:
            return f"{ctx}\n\nENRICHED by {source}"

        config = PluginConfig(
            plugin_name="test",
            label_colors={"deferred": "#7B61FF", "brainstorm": "#1D76DB"},
            enrich_context=_enrich,
        )
        with patch(
            "leyline.deferred_capture.get_current_branch",
            return_value="test",
        ):
            rc = run_capture(
                config,
                [
                    "--title",
                    "T",
                    "--source",
                    "brainstorm",
                    "--context",
                    "Base",
                    "--dry-run",
                ],
            )
        assert rc == 0
        body = json.loads(capsys.readouterr().out)["body"]
        assert "Base\n\nENRICHED by brainstorm" in body

    def test_no_enrich_context_is_fine(self) -> None:
        config = PluginConfig(
            plugin_name="test",
            label_colors={"deferred": "#7B61FF"},
        )
        with patch(
            "leyline.deferred_capture.get_current_branch",
            return_value="test",
        ):
            rc = run_capture(
                config,
                ["--title", "T", "--source", "x", "--context", "C", "--dry-run"],
            )
        assert rc == 0


class TestCreateIssue:
    """create_issue parses the URL gh prints (gh issue create rejects --json)."""

    def test_parses_number_and_url_from_stdout(self) -> None:
        mock = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout="https://github.com/athola/claude-night-market/issues/99\n",
            stderr="",
        )
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            result = create_issue("T", "B", ["deferred", "review"])
        assert result["number"] == 99
        assert result["url"].endswith("/issues/99")

    def test_raises_on_nonzero_returncode(self) -> None:
        mock = subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="label not found"
        )
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            try:
                create_issue("T", "B", ["deferred"])
            except RuntimeError as exc:
                assert "label not found" in str(exc)
            else:  # pragma: no cover - sanity guard
                raise AssertionError("expected RuntimeError on nonzero returncode")

    def test_error_names_the_exit_code_when_stderr_is_empty(self) -> None:
        mock = subprocess.CompletedProcess(args=[], returncode=4, stdout="", stderr="")
        with patch("leyline.deferred_capture.subprocess.run", return_value=mock):
            with pytest.raises(RuntimeError, match="exit 4"):
                create_issue("T", "B", ["deferred"])
