"""Tests for url_detector hook."""

from __future__ import annotations

import io
import json
import os
import sys

import pytest

# Add hooks to path for testing
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../hooks"))

import user_prompt
from _url_detector import extract_urls


class TestExtractUrls:
    """Tests for URL extraction."""

    MULTIPLE_URL_COUNT = 2

    def test_no_urls(self) -> None:
        """Text without URLs should return empty list."""
        assert extract_urls("Hello world, no URLs here.") == []

    def test_http_url(self) -> None:
        """HTTP URLs should be extracted."""
        urls = extract_urls("Check out http://example.com for more.")
        assert "http://example.com" in urls

    def test_https_url(self) -> None:
        """HTTPS URLs should be extracted."""
        urls = extract_urls("See https://example.com/article for details.")
        assert len(urls) == 1
        assert "https://example.com/article" in urls[0]

    def test_multiple_urls(self) -> None:
        """Multiple URLs should be extracted."""
        text = "Visit https://one.com and https://two.com for info."
        urls = extract_urls(text)
        assert len(urls) == self.MULTIPLE_URL_COUNT

    def test_localhost_skipped(self) -> None:
        """Localhost URLs should be skipped."""
        urls = extract_urls("API at http://localhost:3000/api")
        assert len(urls) == 0

    def test_127_0_0_1_skipped(self) -> None:
        """127.0.0.1 URLs should be skipped."""
        urls = extract_urls("Server at http://127.0.0.1:8080")
        assert len(urls) == 0

    def test_image_urls_skipped(self) -> None:
        """Image URLs should be skipped."""
        urls = extract_urls("Image at https://example.com/photo.png")
        assert len(urls) == 0

    def test_video_urls_skipped(self) -> None:
        """Video URLs should be skipped."""
        urls = extract_urls("Video at https://example.com/video.mp4")
        assert len(urls) == 0

    def test_archive_urls_skipped(self) -> None:
        """Archive URLs should be skipped."""
        urls = extract_urls("Download https://example.com/file.zip")
        assert len(urls) == 0

    def test_pdf_urls_skipped(self) -> None:
        """PDF URLs should be skipped (special handling needed)."""
        urls = extract_urls("Paper at https://example.com/paper.pdf")
        assert len(urls) == 0

    def test_article_urls_extracted(self) -> None:
        """Article URLs should be extracted."""
        urls = extract_urls("Read https://blog.example.com/article-title")
        assert len(urls) == 1

    def test_fast_path_no_protocol(self) -> None:
        """Fast path: text without :// should return immediately."""
        # This should be very fast since no URLs possible
        urls = extract_urls("No protocol indicators here at all")
        assert urls == []

    def test_urls_in_markdown(self) -> None:
        """URLs in markdown links should be extracted."""
        text = "Check [this article](https://example.com/article) for more."
        urls = extract_urls(text)
        # Should extract but might include trailing )
        assert any("example.com/article" in url for url in urls)

    def test_complex_url_path(self) -> None:
        """Complex URL paths should be handled."""
        text = "See https://docs.example.com/v2/api/reference#section"
        urls = extract_urls(text)
        assert len(urls) == 1
        assert "docs.example.com" in urls[0]

    def test_url_in_inline_code_drops_the_closing_backtick(self) -> None:
        """Markdown wraps URLs in backticks; the backtick is not the URL's.

        Seen 2026-12-02: a subagent report quoting `https://...rfc2119.txt`
        was offered for intake as ``...rfc2119.txt``` with the backtick.
        """
        urls = extract_urls("Canary was `https://www.rfc-editor.org/rfc/rfc2119.txt`.")
        assert urls == ["https://www.rfc-editor.org/rfc/rfc2119.txt"]

    def test_a_repeated_url_is_listed_once(self) -> None:
        """The intake hint counts URLs; a repeat inflated "N new URL(s)"."""
        text = "See https://example.com/a and again https://example.com/a."
        assert extract_urls(text) == ["https://example.com/a"]

    def test_a_scheme_with_no_host_is_not_a_url(self) -> None:
        """A bare ``https://`` in prose names a scheme, not a page."""
        assert extract_urls("Paths must start with https:// or ./") == []

    def test_claude_code_repo_url_skipped(self) -> None:
        """The Claude Code repo has local docs, so its URLs are not captured."""
        urls = extract_urls("See https://github.com/anthropics/claude-code/issues/1")
        assert urls == []

    def test_claude_code_repo_url_on_www_host_skipped(self) -> None:
        """www.github.com serves the same repo as github.com."""
        urls = extract_urls("See https://www.github.com/anthropics/claude-code")
        assert urls == []

    def test_claude_code_repo_url_with_git_suffix_skipped(self) -> None:
        """A clone URL names the same repo as the web URL."""
        urls = extract_urls("Clone https://github.com/anthropics/claude-code.git")
        assert urls == []

    def test_sibling_repo_sharing_claude_code_prefix_extracted(self) -> None:
        """A repo whose name extends claude-code is a different repo."""
        urls = extract_urls("See https://github.com/anthropics/claude-code-action")
        assert urls == ["https://github.com/anthropics/claude-code-action"]


class TestQuietPathImports:
    """Feature: a prompt with no URL costs nothing but the regex.

    This hook is one of five on UserPromptSubmit, an event that blocks
    the turn and that telemetry showed timing out on roughly 16% of
    prompts. `shared.config` and `shared.deduplication` pull in
    memory_palace.paths and xxhash, about 100ms measured with
    `python -X importtime`, and neither is reachable until a URL has
    already been found. Its sibling `_recall.py` pins the same contract
    for the same reason.
    """

    def test_shared_package_is_not_imported_at_module_scope(self) -> None:
        """Scenario: a promptless-of-URLs turn pays only for the regex."""
        import ast
        from pathlib import Path

        hook = Path(__file__).resolve().parents[2] / "hooks" / "_url_detector.py"
        tree = ast.parse(hook.read_text())
        toplevel = {
            node.module
            for node in tree.body
            if isinstance(node, ast.ImportFrom) and node.module
        }
        toplevel |= {
            alias.name
            for node in tree.body
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        offenders = {
            name for name in toplevel if name.startswith(("shared", "memory_palace"))
        }
        assert not offenders, (
            f"imported at module scope, so every prompt pays for them: {offenders}"
        )


class TestMain:
    """Feature: the hook tells the session which pasted URLs are new.

    `get_config` and `is_known` are imported inside `prompt_context()`, so
    they are patched at their source modules. `is_known` reads the dedup
    index on disk, which is the external dependency here. The prompts carry
    no `+recall`, so the merged entry point adds nothing from recall.
    """

    @staticmethod
    def _run(
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
        stdin_text: str,
        *,
        known: frozenset[str] = frozenset(),
        enabled: bool = True,
    ) -> str:
        import shared.config
        import shared.deduplication

        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin_text))
        monkeypatch.setattr(shared.config, "get_config", lambda: {"enabled": enabled})
        monkeypatch.setattr(shared.deduplication, "is_known", lambda url: url in known)
        with pytest.raises(SystemExit) as exit_info:
            user_prompt.main()
        assert exit_info.value.code == 0
        return capsys.readouterr().out

    @staticmethod
    def _context(out: str) -> str:
        response = json.loads(out)
        assert response["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
        return response["hookSpecificOutput"]["additionalContext"]

    def test_invalid_json_exits_silently(self, monkeypatch, capsys) -> None:
        """Scenario: malformed stdin never blocks the prompt."""
        assert self._run(monkeypatch, capsys, "{not json") == ""

    def test_prompt_without_url_emits_nothing(self, monkeypatch, capsys) -> None:
        """Scenario: the fast path skips prompts with no URL marker."""
        out = self._run(monkeypatch, capsys, json.dumps({"prompt": "hello"}))
        assert out == ""

    def test_bare_www_without_scheme_emits_nothing(self, monkeypatch, capsys) -> None:
        """Scenario: `www.` passes the fast path, but only schemed URLs count."""
        out = self._run(
            monkeypatch, capsys, json.dumps({"prompt": "see www.example.com"})
        )
        assert out == ""

    def test_only_skipped_urls_emit_nothing(self, monkeypatch, capsys) -> None:
        """Scenario: localhost and media links are not knowledge sources."""
        prompt = "http://localhost:3000 and https://example.com/cat.png"
        out = self._run(monkeypatch, capsys, json.dumps({"prompt": prompt}))
        assert out == ""

    def test_disabled_config_emits_nothing(self, monkeypatch, capsys) -> None:
        """Scenario: a user who turned the plugin off gets no context."""
        out = self._run(
            monkeypatch,
            capsys,
            json.dumps({"prompt": "read https://example.com/post"}),
            enabled=False,
        )
        assert out == ""

    def test_new_url_gets_one_short_line(self, monkeypatch, capsys) -> None:
        """Scenario: an unindexed URL is counted on one line.

        The old block listed every URL and repeated an intake instruction:
        152 injections, 46K characters, and the skill it named ran once.
        """
        out = self._run(
            monkeypatch, capsys, json.dumps({"prompt": "https://example.com/post"})
        )
        context = self._context(out)
        assert context.startswith("Memory Palace: 1 new URL(s)")
        assert "\n" not in context
        assert len(context) < 120

    def test_known_url_says_nothing(self, monkeypatch, capsys) -> None:
        """Scenario: a URL already captured produces no context at all."""
        url = "https://example.com/post"
        out = self._run(
            monkeypatch,
            capsys,
            json.dumps({"prompt": url}),
            known=frozenset({url}),
        )
        assert out.strip() == ""

    def test_mixed_urls_count_only_the_new(self, monkeypatch, capsys) -> None:
        """Scenario: new and known URLs in one prompt report the new count."""
        prompt = "https://a.example/one https://b.example/two"
        out = self._run(
            monkeypatch,
            capsys,
            json.dumps({"prompt": prompt}),
            known=frozenset({"https://b.example/two"}),
        )
        context = self._context(out)
        assert "1 new URL(s)" in context
        assert "already indexed" not in context

    def test_a_long_paste_is_still_one_line(self, monkeypatch, capsys) -> None:
        """Scenario: seven URLs are counted, not listed."""
        urls = [f"https://example.com/post-{n}" for n in range(7)]
        out = self._run(monkeypatch, capsys, json.dumps({"prompt": " ".join(urls)}))
        context = self._context(out)
        assert "7 new URL(s)" in context
        assert "post-4" not in context


class TestSubagentReportsAreNotUserLinks:
    """UserPromptSubmit also fires when a background subagent reports back
    (code.claude.com/docs/en/hooks#userpromptsubmit), and the payload has
    no origin field. On 2026-12-02 the hook offered 14 URLs from tome
    agents' reports for intake, including a malformed ``https://``.
    """

    def test_a_task_notification_gets_no_intake_hint(self) -> None:
        """A subagent's report is not offered for knowledge intake."""
        from _url_detector import prompt_context

        prompt = (
            "<task-notification>\n<task-id>a1</task-id>\n<status>completed</status>\n"
            "<result>Fetched https://example.com/report</result>\n</task-notification>"
        )
        assert prompt_context({"prompt": prompt}) is None
