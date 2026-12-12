"""Tests for the herald notification system.

Feature: Standalone notification system
    As a Claude Code plugin developer
    I want a standalone notification library
    So that I can send alerts via GitHub issues and webhooks
    independently of the egregore orchestrator.
"""

from __future__ import annotations

import json
import socket
import subprocess
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest
from notify import (
    AlertContext,
    AlertEvent,
    WebhookURLError,
    alert,
    build_issue_body,
    create_github_alert,
    send_webhook,
    validate_webhook_url,
)


class TestValidateWebhookUrl:
    """Feature: Webhook URL validation prevents SSRF attacks.

    As a plugin operator
    I want webhook URLs validated against SSRF
    So that internal services cannot be reached via webhook config.
    """

    def test_accepts_valid_https_url(self) -> None:
        """Scenario: Valid public HTTPS URL passes validation.

        GIVEN an https URL whose hostname resolves to a public address
        WHEN validating the URL
        THEN the resolved address is returned, so the caller connects to
            the address that passed rather than to a second lookup

        The resolver is stubbed because it is a network boundary: the
        old form called the real DNS for hooks.slack.com and asserted
        nothing, so it passed on an unplugged machine only by raising.
        """
        with patch(
            "socket.getaddrinfo",
            return_value=[
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))
            ],
        ):
            assert (
                validate_webhook_url("https://hooks.slack.com/services/T00/B00/xxx")
                == "8.8.8.8"
            )

    def test_accepts_a_literal_public_ip_without_resolving_it(self) -> None:
        """Scenario: A URL that is already an address needs no lookup.

        GIVEN an https URL whose host is a literal public IP
        WHEN validating the URL
        THEN that address is returned and the resolver is never called
        """
        with patch("socket.getaddrinfo", side_effect=AssertionError("resolved")):
            assert validate_webhook_url("https://1.1.1.1/hook") == "1.1.1.1"

    def test_accepts_https_with_port(self) -> None:
        """Scenario: HTTPS URL with explicit port passes validation.

        GIVEN an https URL with a non-standard port
        WHEN validating the URL
        THEN the resolved address is returned and the port is not part
            of it, because the port is carried separately into --resolve
        """
        with patch(
            "socket.getaddrinfo",
            return_value=[
                (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("9.9.9.9", 8443))
            ],
        ):
            assert validate_webhook_url("https://example.com:8443/webhook") == "9.9.9.9"

    def test_rejects_http_scheme(self) -> None:
        """Scenario: HTTP scheme is rejected.

        Given an http:// URL
        When validating the URL
        Then raises WebhookURLError mentioning https.
        """
        with pytest.raises(WebhookURLError, match="https://"):
            validate_webhook_url("http://example.com/hook")

    def test_rejects_file_scheme(self) -> None:
        """Scenario: file:// scheme is rejected.

        Given a file:// URL
        When validating the URL
        Then raises WebhookURLError mentioning https.
        """
        with pytest.raises(WebhookURLError, match="https://"):
            validate_webhook_url("file:///etc/passwd")

    def test_rejects_ftp_scheme(self) -> None:
        """Scenario: ftp:// scheme is rejected.

        Given an ftp:// URL
        When validating the URL
        Then raises WebhookURLError mentioning https.
        """
        with pytest.raises(WebhookURLError, match="https://"):
            validate_webhook_url("ftp://evil.com/payload")

    def test_rejects_empty_scheme(self) -> None:
        """Scenario: URL with no scheme is rejected.

        Given a URL with no scheme
        When validating the URL
        Then raises WebhookURLError mentioning https.
        """
        with pytest.raises(WebhookURLError, match="https://"):
            validate_webhook_url("example.com/hook")

    def test_rejects_localhost(self) -> None:
        """Scenario: localhost is rejected.

        Given https://localhost
        When validating the URL
        Then raises WebhookURLError mentioning localhost.
        """
        with pytest.raises(WebhookURLError, match="localhost"):
            validate_webhook_url("https://localhost/admin")

    def test_rejects_localhost_localdomain(self) -> None:
        """Scenario: localhost.localdomain is rejected.

        Given https://localhost.localdomain
        When validating the URL
        Then raises WebhookURLError mentioning localhost.
        """
        with pytest.raises(WebhookURLError, match="localhost"):
            validate_webhook_url("https://localhost.localdomain/admin")

    def test_rejects_127_0_0_1(self) -> None:
        """Scenario: IPv4 loopback 127.0.0.1 is rejected.

        Given https://127.0.0.1
        When validating the URL
        Then raises WebhookURLError mentioning private/reserved.
        """
        with pytest.raises(WebhookURLError, match="private/reserved"):
            validate_webhook_url("https://127.0.0.1/admin")

    def test_rejects_0_0_0_0(self) -> None:
        """Scenario: 0.0.0.0 is rejected.

        Given https://0.0.0.0
        When validating the URL
        Then raises WebhookURLError mentioning private/reserved.
        """
        with pytest.raises(WebhookURLError, match="private/reserved"):
            validate_webhook_url("https://0.0.0.0/admin")

    @pytest.mark.parametrize(
        "ip",
        [
            "10.0.0.1",
            "10.255.255.255",
            "172.16.0.1",
            "172.31.255.255",
            "192.168.0.1",
            "192.168.1.100",
        ],
        ids=[
            "10.0.0.1",
            "10.255.255.255",
            "172.16.0.1",
            "172.31.255.255",
            "192.168.0.1",
            "192.168.1.100",
        ],
    )
    def test_rejects_private_ip_ranges(self, ip: str) -> None:
        """Scenario: Private IP ranges are rejected.

        Given an https URL pointing to a private IP
        When validating the URL
        Then raises WebhookURLError mentioning private/reserved.
        """
        with pytest.raises(WebhookURLError, match="private/reserved"):
            validate_webhook_url(f"https://{ip}/hook")

    @pytest.mark.parametrize(
        "ip", ["100.100.100.200", "100.64.0.1", "224.0.0.1", "239.1.2.3"]
    )
    def test_rejects_shared_and_multicast_ranges(self, ip: str) -> None:
        """CGNAT space holds cloud metadata endpoints; multicast is not a host.

        100.100.100.200 is Alibaba Cloud's metadata service, and none of
        is_private, is_reserved or is_loopback covers 100.64.0.0/10.
        """
        with pytest.raises(WebhookURLError, match="private/reserved"):
            validate_webhook_url(f"https://{ip}/hook")

    @pytest.mark.parametrize("ip", ["100.100.100.200", "224.0.0.1"])
    def test_rejects_a_hostname_resolving_to_shared_or_multicast(self, ip: str) -> None:
        """The resolved-name path refuses the same ranges a literal does."""
        with patch(
            "socket.getaddrinfo",
            return_value=[(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, 443))],
        ):
            with pytest.raises(WebhookURLError, match="resolves to private/reserved"):
                validate_webhook_url("https://metadata.example.com/hook")

    def test_a_public_address_is_accepted(self) -> None:
        """The check must not refuse the internet."""
        assert validate_webhook_url("https://8.8.8.8/hook") == "8.8.8.8"

    def test_rejects_ipv6_loopback(self) -> None:
        """Scenario: IPv6 loopback ::1 is rejected.

        Given https://[::1]
        When validating the URL
        Then raises WebhookURLError mentioning private/reserved.
        """
        with pytest.raises(WebhookURLError, match="private/reserved"):
            validate_webhook_url("https://[::1]/hook")

    def test_rejects_empty_hostname(self) -> None:
        """Scenario: URL with empty hostname is rejected.

        Given https:///path (no hostname)
        When validating the URL
        Then raises WebhookURLError mentioning no hostname.
        """
        with pytest.raises(WebhookURLError, match="no hostname"):
            validate_webhook_url("https:///path")

    def test_rejects_unresolvable_hostname(self) -> None:
        """Scenario: Unresolvable hostname is rejected (fail-closed).

        Given a hostname that fails DNS resolution
        When validating the URL
        Then raises WebhookURLError for SSRF safety.
        """
        with patch(
            "socket.getaddrinfo",
            side_effect=socket.gaierror("Name resolution failed"),
        ):
            with pytest.raises(WebhookURLError, match="Cannot resolve"):
                validate_webhook_url("https://evil-rebind.example.com/hook")

    @pytest.mark.parametrize("control", ["\n", "\r", "\t", "\x00", "\x7f"])
    def test_rejects_control_characters_before_resolving(self, control: str) -> None:
        """Scenario: a control character cannot reach the curl config.

        Given a URL carrying a newline, carriage return, tab, NUL or DEL
        When validating the URL
        Then raises WebhookURLError without resolving the hostname.

        The URL is written to curl's stdin config, where a newline ends
        the ``url`` line and the next line is read as a curl option.
        """
        url = f"https://hooks.slack.com/x{control}write-out = INJECTED{control}#"
        with patch("socket.getaddrinfo", side_effect=AssertionError("resolved")):
            with pytest.raises(WebhookURLError, match="control character"):
                validate_webhook_url(url)

    def test_send_webhook_rejects_invalid_url(self) -> None:
        """Scenario: send_webhook rejects non-https URL.

        Given an http URL
        When calling send_webhook
        Then returns False without making a request.
        """
        result = send_webhook(
            url="http://internal-service.local/api",
            event=AlertEvent.CRASH,
            detail="test",
        )
        assert result is False

    @patch("subprocess.run")
    def test_send_webhook_rejects_private_ip(self, mock_run: MagicMock) -> None:
        """Scenario: send_webhook rejects private IP without calling curl.

        Given a private IP webhook URL
        When calling send_webhook
        Then returns False and subprocess.run is not called.
        """
        result = send_webhook(
            url="https://192.168.1.1/hook",
            event=AlertEvent.CRASH,
        )
        assert result is False
        mock_run.assert_not_called()

    @patch("subprocess.run")
    def test_alert_with_invalid_webhook_returns_false(
        self, mock_run: MagicMock
    ) -> None:
        """Scenario: alert() returns False when all channels fail.

        Given an invalid webhook URL and disabled GitHub method
        When calling alert()
        Then returns False, and no request was attempted.

        Both paths that could return True used to be patched to False, so
        the assertion held whatever alert() did with the URL. The real
        send_webhook now runs and rejects the URL itself: http is not
        https, and localhost is not a public address.
        """
        result = alert(
            event=AlertEvent.CRASH,
            webhook_url="http://localhost/admin",
            overseer_method="none",
        )
        assert result is False
        mock_run.assert_not_called()


class TestBuildIssueBody:
    """Feature: Issue body formatting for GitHub alerts.

    As a notification consumer
    I want well-formatted GitHub issue bodies
    So that alerts are easy to read and triage.
    """

    def test_crash_event_contains_key_fields(self) -> None:
        """Scenario: Crash event body includes all context fields.

        Given a crash event with full context
        When building the issue body
        Then all fields appear in the output.
        """
        ctx = AlertContext(
            work_item_id="WI-42",
            work_item_ref="feature/login",
            stage="build",
            step="compile",
            detail="Segfault in module X",
        )
        body = build_issue_body(event=AlertEvent.CRASH, ctx=ctx)
        assert "crash" in body.lower()
        assert "WI-42" in body
        assert "feature/login" in body
        assert "build" in body
        assert "compile" in body
        assert "Segfault in module X" in body

    def test_completion_event(self) -> None:
        """Scenario: Completion event body includes detail.

        Given a completion event with work item and detail
        When building the issue body
        Then both appear in the output.
        """
        ctx = AlertContext(
            work_item_id="WI-99",
            detail="All tasks finished successfully",
        )
        body = build_issue_body(event=AlertEvent.COMPLETION, ctx=ctx)
        assert "completion" in body.lower()
        assert "WI-99" in body
        assert "All tasks finished successfully" in body

    def test_rate_limit_event(self) -> None:
        """Scenario: Rate limit event includes stage and detail.

        Given a rate_limit event with stage and detail
        When building the issue body
        Then both appear in the output.
        """
        ctx = AlertContext(stage="deploy", detail="API quota exceeded")
        body = build_issue_body(event=AlertEvent.RATE_LIMIT, ctx=ctx)
        assert "rate_limit" in body.lower() or "rate limit" in body.lower()
        assert "deploy" in body
        assert "API quota exceeded" in body

    def test_body_with_alert_context(self) -> None:
        """Scenario: AlertContext object provides all fields.

        Given an AlertContext with all fields populated
        When building the issue body with ctx=
        Then all context fields appear in the output.
        """
        ctx = AlertContext(
            work_item_id="WI-10",
            work_item_ref="fix/auth",
            stage="test",
            step="unit",
            detail="Timeout in auth module",
        )
        body = build_issue_body(event=AlertEvent.CRASH, ctx=ctx)
        assert "WI-10" in body
        assert "fix/auth" in body
        assert "test" in body
        assert "unit" in body
        assert "Timeout in auth module" in body

    def test_body_without_detail_shows_placeholder(self) -> None:
        """Scenario: Missing detail shows placeholder text.

        Given no detail argument
        When building the issue body
        Then a placeholder message appears.
        """
        body = build_issue_body(event=AlertEvent.COMPLETION, ctx=AlertContext())
        assert "No additional detail provided" in body

    @pytest.mark.parametrize(
        "event",
        list(AlertEvent),
        ids=[e.value for e in AlertEvent],
    )
    def test_body_includes_event_value(self, event: AlertEvent) -> None:
        """Scenario: Every event type appears in the body.

        Given any AlertEvent enum value
        When building the issue body
        Then the event's string value appears in the output.
        """
        body = build_issue_body(event=event, ctx=AlertContext())
        assert event.value in body

    def test_default_source_is_herald(self) -> None:
        """Scenario: Default source label is 'herald'.

        Given no explicit source argument
        When building the issue body
        Then the heading uses 'Herald' as prefix.
        """
        body = build_issue_body(event=AlertEvent.CRASH, ctx=AlertContext())
        assert "Herald Alert" in body

    def test_custom_source_label(self) -> None:
        """Scenario: Custom source label overrides default.

        Given source="egregore"
        When building the issue body
        Then the heading uses 'Egregore' as prefix.
        """
        body = build_issue_body(
            event=AlertEvent.CRASH,
            ctx=AlertContext(),
            source="egregore",
        )
        assert "Egregore Alert" in body


class TestCreateGithubAlert:
    """Feature: GitHub issue creation via gh CLI.

    As an alerting system
    I want to create GitHub issues for alerts
    So that human overseers are notified through their workflow.
    """

    @patch("subprocess.run")
    def test_calls_gh_issue_create(self, mock_run: MagicMock) -> None:
        """Scenario: Successful issue creation.

        Given valid title, body, and labels
        When creating a GitHub alert
        Then gh CLI is called with correct arguments and returns True.
        """
        mock_run.return_value = MagicMock(returncode=0)
        result = create_github_alert(
            title="[herald] Crash detected",
            body="Something broke",
            labels=["bug", "herald"],
        )
        assert result is True
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert "gh" in cmd
        assert "issue" in cmd
        assert "create" in cmd
        title_idx = cmd.index("--title")
        assert cmd[title_idx + 1] == "[herald] Crash detected"
        body_idx = cmd.index("--body")
        assert cmd[body_idx + 1] == "Something broke"
        label_idx = cmd.index("--label")
        assert "bug" in cmd[label_idx + 1]

    @patch("subprocess.run")
    def test_without_labels(self, mock_run: MagicMock) -> None:
        """Scenario: Issue creation without labels omits --label flag.

        Given no labels argument
        When creating a GitHub alert
        Then --label is not in the command.
        """
        mock_run.return_value = MagicMock(returncode=0)
        result = create_github_alert(title="Test", body="Body")
        assert result is True
        cmd = mock_run.call_args[0][0]
        assert "--label" not in cmd

    @patch("subprocess.run")
    def test_a_missing_label_does_not_lose_the_alert(self, mock_run: MagicMock) -> None:
        """The alert is filed even when the repository lacks its labels.

        A repository without `herald` and `crash` labels got no issue at
        all, so the crash went unreported.
        """
        mock_run.side_effect = [
            MagicMock(returncode=1, stderr="could not add label: 'crash' not found"),
            MagicMock(returncode=0, stdout="https://github.com/o/r/issues/9"),
        ]
        assert create_github_alert(title="T", body="B", labels=["crash"]) is True
        assert mock_run.call_count == 2
        assert "--label" not in mock_run.call_args_list[1][0][0]

    @patch("subprocess.run")
    def test_a_failure_unrelated_to_labels_is_not_retried(
        self, mock_run: MagicMock
    ) -> None:
        """Only a label refusal is worth a second attempt."""
        mock_run.return_value = MagicMock(
            returncode=1, stderr="HTTP 401: Bad credentials"
        )
        assert create_github_alert(title="T", body="B", labels=["crash"]) is False
        assert mock_run.call_count == 1

    @patch("subprocess.run")
    def test_returns_false_on_nonzero_exit(self, mock_run: MagicMock) -> None:
        """Scenario: gh CLI error returns False.

        Given gh CLI returns a nonzero exit code
        When creating a GitHub alert
        Then returns False.
        """
        mock_run.return_value = MagicMock(returncode=1, stderr="auth required")
        result = create_github_alert(title="Fail", body="Body")
        assert result is False

    @patch("subprocess.run", side_effect=FileNotFoundError)
    def test_returns_false_when_gh_not_found(self, mock_run: MagicMock) -> None:
        """Scenario: Missing gh CLI returns False.

        Given gh CLI is not installed
        When creating a GitHub alert
        Then returns False.
        """
        result = create_github_alert(title="Fail", body="Body")
        assert result is False

    @patch(
        "subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="gh", timeout=30),
    )
    def test_returns_false_on_timeout(self, mock_run: MagicMock) -> None:
        """Scenario: gh CLI timeout returns False.

        Given gh CLI times out after 30 seconds
        When creating a GitHub alert
        Then returns False.
        """
        result = create_github_alert(title="Fail", body="Body")
        assert result is False


class TestSendWebhook:
    """Feature: Webhook notification delivery.

    As a plugin operator
    I want webhook notifications sent to Slack, Discord, or generic endpoints
    So that I receive alerts in my preferred communication channel.
    """

    @pytest.fixture(autouse=True)
    def _public_dns(self) -> Iterator[None]:
        """Answer DNS with a public address, so tests reach curl on any network.

        A resolver that maps example.com to 127.0.0.1 made validation
        reject the URL first, and the curl-error tests passed without
        reaching curl. Tests that patch validate_webhook_url still win.
        """
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", 443))]
        with patch("socket.getaddrinfo", return_value=answer):
            yield

    @patch("subprocess.run")
    def test_generic_format(self, mock_run: MagicMock) -> None:
        """Scenario: Generic webhook includes event, detail, and source.

        Given generic webhook format
        When sending a webhook
        Then payload contains event, detail, and source fields.
        """
        mock_run.return_value = MagicMock(returncode=0)
        result = send_webhook(
            url="https://example.com/hook",
            event=AlertEvent.CRASH,
            detail="Server down",
            webhook_format="generic",
        )
        assert result is True
        mock_run.assert_called_once()
        cmd = mock_run.call_args[0][0]
        assert "curl" in cmd
        d_idx = cmd.index("-d")
        payload = json.loads(cmd[d_idx + 1])
        assert payload["event"] == "crash"
        assert payload["detail"] == "Server down"
        assert payload["source"] == "herald"

    @pytest.mark.parametrize(
        ("fmt", "key"),
        [
            ("slack", "text"),
            ("discord", "content"),
        ],
        ids=["slack-format", "discord-format"],
    )
    @patch("subprocess.run")
    @patch("notify.validate_webhook_url")
    def test_chat_formats(
        self, mock_validate: MagicMock, mock_run: MagicMock, fmt: str, key: str
    ) -> None:
        """Scenario: Chat platform formats use correct payload key.

        Given a slack or discord webhook format
        When sending a webhook
        Then the payload uses the platform-specific key.
        """
        mock_run.return_value = MagicMock(returncode=0)
        result = send_webhook(
            url="https://hooks.example.com",
            event=AlertEvent.PIPELINE_FAILURE,
            detail="Build broken",
            webhook_format=fmt,
        )
        assert result is True
        cmd = mock_run.call_args[0][0]
        d_idx = cmd.index("-d")
        payload = json.loads(cmd[d_idx + 1])
        assert key in payload
        assert "pipeline_failure" in payload[key]
        assert "Build broken" in payload[key]

    @patch("notify.validate_webhook_url", return_value="203.0.113.10")
    @patch("subprocess.run")
    def test_returns_false_on_nonzero_exit(
        self, mock_run: MagicMock, mock_validate: MagicMock
    ) -> None:
        """Scenario: curl error returns False.

        Given curl returns a nonzero exit code
        When sending a webhook
        Then returns False, and curl was actually invoked.

        The URL used to be "https://bad.url", which validate_webhook_url
        rejects before curl is ever reached, so the returncode branch this
        test names was never executed and could be deleted green. The
        validator is stubbed to a documentation-range address so the test
        exercises the branch it claims to.
        """
        mock_run.return_value = MagicMock(returncode=1, stderr="connection refused")
        result = send_webhook(
            url="https://hooks.example.com/endpoint", event=AlertEvent.CRASH
        )
        assert result is False
        mock_run.assert_called_once()

    @patch("subprocess.run", side_effect=FileNotFoundError)
    def test_returns_false_when_curl_not_found(self, mock_run: MagicMock) -> None:
        """Scenario: Missing curl returns False.

        Given curl is not installed
        When sending a webhook
        Then returns False.
        """
        result = send_webhook(url="https://example.com", event=AlertEvent.CRASH)
        assert result is False

    @patch(
        "subprocess.run",
        side_effect=subprocess.TimeoutExpired(cmd="curl", timeout=15),
    )
    def test_returns_false_on_timeout(self, mock_run: MagicMock) -> None:
        """Scenario: curl timeout returns False.

        Given curl times out after 15 seconds
        When sending a webhook
        Then returns False.
        """
        result = send_webhook(url="https://example.com", event=AlertEvent.CRASH)
        assert result is False

    @patch("subprocess.run")
    def test_webhook_without_detail(self, mock_run: MagicMock) -> None:
        """Scenario: Webhook without detail sends event-only message.

        Given no detail argument
        When sending a slack webhook
        Then message contains only the event prefix.
        """
        mock_run.return_value = MagicMock(returncode=0)
        send_webhook(
            url="https://hooks.slack.com/x",
            event=AlertEvent.WATCHDOG_RELAUNCH,
            webhook_format="slack",
        )
        cmd = mock_run.call_args[0][0]
        d_idx = cmd.index("-d")
        payload = json.loads(cmd[d_idx + 1])
        assert "watchdog_relaunch" in payload["text"]

    @patch("subprocess.run")
    def test_custom_source_in_generic_payload(self, mock_run: MagicMock) -> None:
        """Scenario: Custom source appears in generic webhook payload.

        Given source="egregore"
        When sending a generic webhook
        Then payload source field is "egregore".
        """
        mock_run.return_value = MagicMock(returncode=0)
        send_webhook(
            url="https://example.com/hook",
            event=AlertEvent.CRASH,
            source="egregore",
        )
        cmd = mock_run.call_args[0][0]
        d_idx = cmd.index("-d")
        payload = json.loads(cmd[d_idx + 1])
        assert payload["source"] == "egregore"

    @patch("subprocess.run")
    def test_custom_source_in_slack_prefix(self, mock_run: MagicMock) -> None:
        """Scenario: Custom source appears in slack message prefix.

        Given source="egregore" and webhook_format="slack"
        When sending a webhook
        Then the text contains [egregore] prefix.
        """
        mock_run.return_value = MagicMock(returncode=0)
        send_webhook(
            url="https://hooks.slack.com/x",
            event=AlertEvent.CRASH,
            detail="test",
            webhook_format="slack",
            source="egregore",
        )
        cmd = mock_run.call_args[0][0]
        d_idx = cmd.index("-d")
        payload = json.loads(cmd[d_idx + 1])
        assert "[egregore]" in payload["text"]


class TestAlert:
    """Feature: Top-level alert dispatcher.

    As a plugin developer
    I want a single alert() function that routes to multiple channels
    So that I do not need to call individual notification methods.
    """

    @patch("notify.create_github_alert", return_value=True)
    def test_github_repo_owner_method_creates_issue(
        self, mock_create: MagicMock
    ) -> None:
        """Scenario: GitHub repo owner method creates an issue.

        Given overseer_method="github-repo-owner"
        When calling alert()
        Then a GitHub issue is created with herald labels.
        """
        ctx = AlertContext(detail="System failure")
        result = alert(
            event=AlertEvent.CRASH,
            overseer_method="github-repo-owner",
            ctx=ctx,
        )
        assert result is True
        mock_create.assert_called_once()
        call_kwargs = mock_create.call_args[1]
        assert "herald" in call_kwargs["title"]
        assert "crash" in call_kwargs["title"]
        assert "herald" in call_kwargs["labels"]

    @patch("notify.create_github_alert", return_value=True)
    def test_alert_includes_work_item_id_in_title(self, mock_create: MagicMock) -> None:
        """Scenario: Work item ID appears in issue title.

        Given a work_item_id="WI-55"
        When calling alert()
        Then the GitHub issue title includes WI-55.
        """
        alert(
            event=AlertEvent.PIPELINE_FAILURE,
            ctx=AlertContext(work_item_id="WI-55"),
        )
        title = mock_create.call_args[1]["title"]
        assert "WI-55" in title

    @patch("notify.send_webhook", return_value=True)
    @patch("notify.create_github_alert", return_value=False)
    def test_webhook_fallback_when_github_fails(
        self, mock_gh: MagicMock, mock_wh: MagicMock
    ) -> None:
        """Scenario: Webhook succeeds when GitHub fails.

        Given GitHub alert creation fails
        When calling alert() with a webhook URL
        Then returns True because webhook succeeded.
        """
        result = alert(
            event=AlertEvent.RATE_LIMIT,
            webhook_url="https://hooks.slack.com/x",
            webhook_format="slack",
            ctx=AlertContext(detail="Rate limited"),
        )
        assert result is True
        mock_wh.assert_called_once()
        assert mock_wh.call_args[1]["url"] == "https://hooks.slack.com/x"
        assert mock_wh.call_args[1]["webhook_format"] == "slack"

    @patch("notify.send_webhook", return_value=False)
    @patch("notify.create_github_alert", return_value=False)
    def test_returns_false_when_all_methods_fail(
        self, mock_gh: MagicMock, mock_wh: MagicMock
    ) -> None:
        """Scenario: All notification channels fail returns False.

        Given both GitHub and webhook fail
        When calling alert()
        Then returns False.
        """
        result = alert(
            event=AlertEvent.CRASH,
            webhook_url="https://bad.url",
        )
        assert result is False

    @patch("notify.create_github_alert", return_value=True)
    def test_alert_with_context_object(self, mock_create: MagicMock) -> None:
        """Scenario: AlertContext object provides all fields to alert().

        Given an AlertContext with all fields
        When calling alert()
        Then the issue body includes all context fields.
        """
        ctx = AlertContext(
            work_item_id="WI-77",
            work_item_ref="main",
            stage="deploy",
            step="rollout",
            detail="Rollout complete",
        )
        result = alert(event=AlertEvent.COMPLETION, ctx=ctx)
        assert result is True
        body = mock_create.call_args[1]["body"]
        assert "WI-77" in body
        assert "deploy" in body
        assert "Rollout complete" in body

    @patch("notify.send_webhook", return_value=True)
    @patch("notify.create_github_alert", return_value=False)
    def test_no_webhook_url_skips_webhook(
        self, mock_create: MagicMock, mock_wh: MagicMock
    ) -> None:
        """Scenario: No webhook URL means only GitHub is attempted.

        Given no webhook_url
        When calling alert()
        Then only GitHub is tried, not webhooks.
        """
        result = alert(
            event=AlertEvent.CRASH,
            overseer_method="github-repo-owner",
        )
        assert result is False
        mock_create.assert_called_once()
        mock_wh.assert_not_called()

    @patch("notify.create_github_alert", return_value=True)
    @patch("notify.send_webhook", return_value=True)
    def test_non_github_method_skips_github(
        self, mock_wh: MagicMock, mock_create: MagicMock
    ) -> None:
        """Scenario: Non-github method skips issue creation.

        Given overseer_method="webhook-only"
        When calling alert() with a webhook URL
        Then only the webhook is called.
        """
        result = alert(
            event=AlertEvent.WATCHDOG_RELAUNCH,
            overseer_method="webhook-only",
            webhook_url="https://example.com/hook",
        )
        assert result is True
        mock_wh.assert_called_once()
        mock_create.assert_not_called()

    @patch("notify.create_github_alert", return_value=True)
    def test_custom_source_passed_to_github(self, mock_create: MagicMock) -> None:
        """Scenario: Custom source label appears in GitHub issue.

        Given source="egregore"
        When calling alert()
        Then the issue title and labels use "egregore".
        """
        alert(
            event=AlertEvent.CRASH,
            ctx=AlertContext(source="egregore"),
        )
        call_kwargs = mock_create.call_args[1]
        assert "[egregore]" in call_kwargs["title"]
        assert "egregore" in call_kwargs["labels"]

    @patch("notify.send_webhook", return_value=True)
    def test_custom_source_passed_to_webhook(self, mock_wh: MagicMock) -> None:
        """Scenario: Custom source label flows to webhook.

        Given source="egregore" and a webhook URL
        When calling alert()
        Then send_webhook receives source="egregore".
        """
        alert(
            event=AlertEvent.CRASH,
            overseer_method="none",
            webhook_url="https://example.com/hook",
            ctx=AlertContext(source="egregore"),
        )
        assert mock_wh.call_args[1]["source"] == "egregore"


class TestWebhookAddressPinning:
    """The address the validator approved is the address curl connects to.

    validate_webhook_url() resolved the hostname and rejected private
    ranges, then send_webhook() handed the hostname to curl, which
    resolved it again. A rebinding DNS server answers the first lookup
    with a public address and the second with 127.0.0.1, and the guard
    passes a request it was written to stop.
    """

    _PUBLIC = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]

    def test_validate_returns_the_address_it_approved(self) -> None:
        """The validator's verdict includes which address passed."""
        with patch("socket.getaddrinfo", return_value=self._PUBLIC):
            assert validate_webhook_url("https://example.com/hook") == "93.184.216.34"

    def test_validate_returns_a_literal_address_unchanged(self) -> None:
        """A literal public IP needs no lookup and pins to itself."""
        assert validate_webhook_url("https://93.184.216.34/hook") == "93.184.216.34"

    @patch("subprocess.run")
    def test_send_webhook_pins_curl_to_the_validated_address(
        self, mock_run: MagicMock
    ) -> None:
        """Curl gets --resolve host:port:addr so it cannot re-resolve."""
        mock_run.return_value = MagicMock(returncode=0)
        with patch("socket.getaddrinfo", return_value=self._PUBLIC):
            assert send_webhook(url="https://example.com/hook", event=AlertEvent.CRASH)
        cmd = mock_run.call_args[0][0]
        assert "--resolve" in cmd
        assert cmd[cmd.index("--resolve") + 1] == "example.com:443:93.184.216.34"

    @patch("subprocess.run")
    def test_pin_uses_the_url_port_when_one_is_given(self, mock_run: MagicMock) -> None:
        """A non-default port is part of the pin, or curl ignores it."""
        mock_run.return_value = MagicMock(returncode=0)
        with patch("socket.getaddrinfo", return_value=self._PUBLIC):
            send_webhook(url="https://example.com:8443/hook", event=AlertEvent.CRASH)
        cmd = mock_run.call_args[0][0]
        assert cmd[cmd.index("--resolve") + 1] == "example.com:8443:93.184.216.34"

    @patch("subprocess.run")
    def test_ipv6_pin_is_bracketed_for_curl(self, mock_run: MagicMock) -> None:
        """Curl parses host:port:addr, so a bare IPv6 address would split."""
        mock_run.return_value = MagicMock(returncode=0)
        public_v6 = [
            (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2606:4700::1111", 0, 0, 0))
        ]
        with patch("socket.getaddrinfo", return_value=public_v6):
            send_webhook(url="https://example.com/hook", event=AlertEvent.CRASH)
        cmd = mock_run.call_args[0][0]
        assert cmd[cmd.index("--resolve") + 1] == "example.com:443:[2606:4700::1111]"

    @pytest.mark.parametrize("private", ["127.0.0.1", "10.0.0.5", "169.254.169.254"])
    def test_hostname_resolving_to_a_private_address_is_rejected(
        self, private: str
    ) -> None:
        """A public-looking name that resolves inward is refused."""
        answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (private, 0))]
        with patch("socket.getaddrinfo", return_value=answer):
            with pytest.raises(WebhookURLError, match="resolves to private"):
                validate_webhook_url("https://innocent.example.com/hook")

    def test_one_private_answer_among_public_ones_is_rejected(self) -> None:
        """Every resolved address is checked, not only the first."""
        mixed = self._PUBLIC + [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.1", 0))
        ]
        with patch("socket.getaddrinfo", return_value=mixed):
            with pytest.raises(WebhookURLError, match="192.168.1.1"):
                validate_webhook_url("https://example.com/hook")


class TestWebhookFailuresAndSecrets:
    """HTTP errors fail the send; the secret URL path never leaks."""

    _PUBLIC = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 0))]
    _URL = "https://example.com/services/T000/B000/SECRETTOKEN"

    @patch("subprocess.run")
    def test_curl_fails_on_http_error_status(self, mock_run: MagicMock) -> None:
        """Without --fail curl exits 0 on a 404 from a revoked webhook."""
        mock_run.return_value = MagicMock(returncode=0)
        with patch("socket.getaddrinfo", return_value=self._PUBLIC):
            send_webhook(url=self._URL, event=AlertEvent.CRASH)
        assert "--fail" in mock_run.call_args[0][0]

    def test_out_of_range_port_is_a_rejected_url(self) -> None:
        with pytest.raises(WebhookURLError):
            validate_webhook_url("https://example.com:99999/hook")

    def test_out_of_range_port_returns_false_from_send(self) -> None:
        """The documented contract is True/False, not an exception."""
        with patch("socket.getaddrinfo", return_value=self._PUBLIC):
            assert (
                send_webhook("https://example.com:99999/hook", AlertEvent.CRASH)
                is False
            )

    @patch("subprocess.run")
    def test_secret_path_is_not_in_argv_or_logs(
        self, mock_run: MagicMock, caplog: pytest.LogCaptureFixture
    ) -> None:
        """The path is the credential; argv is visible to other local users."""
        mock_run.return_value = MagicMock(returncode=0)
        with (
            patch("socket.getaddrinfo", return_value=self._PUBLIC),
            caplog.at_level("DEBUG"),
        ):
            assert send_webhook(url=self._URL, event=AlertEvent.CRASH)
        assert not any("SECRETTOKEN" in arg for arg in mock_run.call_args[0][0])
        assert "SECRETTOKEN" in mock_run.call_args[1]["input"]
        assert "SECRETTOKEN" not in caplog.text

    @patch("subprocess.run")
    def test_config_line_round_trips_quote_and_backslash(
        self, mock_run: MagicMock
    ) -> None:
        """A quote or backslash in the path reaches curl as the same URL.

        curl reads a double-quoted config value with backslash escapes,
        so unescaping the value written to stdin must give back the URL.
        """
        url = 'https://hooks.example.com/a"b\\c'
        mock_run.return_value = MagicMock(returncode=0)
        with patch("socket.getaddrinfo", return_value=self._PUBLIC):
            assert send_webhook(url=url, event=AlertEvent.CRASH)
        config = mock_run.call_args[1]["input"]
        assert config.count("\n") == 1
        assert config.startswith('url = "') and config.endswith('"\n')
        quoted = config[len('url = "') : -len('"\n')]
        unescaped = []
        chars = iter(quoted)
        for char in chars:
            if char == "\\":
                unescaped.append(next(chars))
            else:
                assert char != '"', "unescaped quote ends the value early"
                unescaped.append(char)
        assert "".join(unescaped) == url
