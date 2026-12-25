#!/usr/bin/env python3
"""Herald notification system.

Provides GitHub issue alerts and webhook support for agent workflows
and CI. Sends notifications on crashes, rate limits, pipeline
failures, completions, and watchdog relaunches.
"""

from __future__ import annotations

import enum
import ipaddress
import json
import logging
import socket
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class WebhookURLError(ValueError):
    """Raised when a webhook URL fails validation."""


def validate_webhook_url(url: str) -> str:
    """Validate that a webhook URL is safe to request.

    Only ``https://`` URLs pointing to public IP addresses are
    allowed.  This prevents SSRF attacks where an attacker who
    controls webhook configuration could reach internal services.

    Args:
        url: The webhook URL to validate.

    Returns:
        The address that passed, so the caller can connect to that
        address and not to whatever a second lookup returns. A DNS
        answer can change between the check and the request. Pinning
        the checked address is what makes the check hold.

    Raises:
        WebhookURLError: If the URL contains a control character, uses
            a forbidden scheme, points to localhost, or resolves to a
            private/reserved IP range.

    """
    # The URL becomes a line of curl's stdin config, where a newline ends
    # the value and starts a new curl option. urlparse strips tab, CR and
    # LF, so it is the raw string that gets checked.
    if any(ord(char) < 0x20 or ord(char) == 0x7F for char in url):
        raise WebhookURLError("Webhook URL contains a control character")

    parsed = urlparse(url)

    # Scheme must be https
    if parsed.scheme != "https":
        raise WebhookURLError(
            f"Webhook URL must use https:// scheme, got {parsed.scheme!r}"
        )

    hostname = parsed.hostname or ""
    # urlparse checks the port's range only when it is read.
    try:
        _ = parsed.port
    except ValueError as exc:
        raise WebhookURLError(f"Webhook URL has an invalid port: {exc}") from exc

    # Reject empty hostname
    if not hostname:
        raise WebhookURLError("Webhook URL has no hostname")

    # Reject localhost variants
    localhost_names = {"localhost", "localhost.localdomain"}
    if hostname.lower() in localhost_names:
        raise WebhookURLError(f"Webhook URL must not target localhost ({hostname!r})")

    # Check if hostname is an IP address and reject private/reserved ranges
    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        # DNS name: resolve and validate all addresses
        try:
            results = socket.getaddrinfo(hostname, None)
        except socket.gaierror:
            raise WebhookURLError(
                f"Cannot resolve hostname {hostname!r} -- rejecting for SSRF safety"
            ) from None
        for _family, _type, _proto, _canon, sockaddr in results:
            resolved = ipaddress.ip_address(sockaddr[0])
            if _not_a_public_host(resolved):
                raise WebhookURLError(
                    f"Webhook URL hostname {hostname!r} resolves to "
                    f"private/reserved IP ({sockaddr[0]})"
                ) from None
        return str(results[0][4][0])

    if _not_a_public_host(addr):
        raise WebhookURLError(
            f"Webhook URL must not target private/reserved IP ({hostname})"
        )
    return str(addr)


def _not_a_public_host(addr: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return whether a webhook must not reach this address.

    ``is_global`` covers the private, loopback, link-local and reserved
    ranges plus the CGNAT block 100.64.0.0/10, where some cloud metadata
    endpoints sit. Multicast is added because ``is_global`` calls parts of
    it global, and a multicast group is not a webhook host.
    """
    return not addr.is_global or addr.is_multicast


class AlertEvent(enum.Enum):
    """Types of alert events the notification system can emit."""

    CRASH = "crash"
    RATE_LIMIT = "rate_limit"
    PIPELINE_FAILURE = "pipeline_failure"
    COMPLETION = "completion"
    WATCHDOG_RELAUNCH = "watchdog_relaunch"


@dataclass
class AlertContext:
    """Shared context for alert notifications."""

    work_item_id: str = ""
    work_item_ref: str = ""
    stage: str = ""
    step: str = ""
    detail: str = ""
    source: str = "herald"


def build_issue_body(
    event: AlertEvent,
    ctx: AlertContext,
    source: str = "herald",
) -> str:
    """Build a markdown body for a GitHub issue alert.

    Args:
        event: The alert event type.
        ctx: AlertContext with shared parameters.
        source: Label prefix for the alert (default "herald").

    Returns:
        Markdown-formatted issue body string.

    """
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lines: list[str] = [
        f"## {source.title()} Alert: {event.value}",
        "",
        f"**Event:** `{event.value}`",
        f"**Timestamp:** {timestamp}",
    ]

    if ctx.work_item_id:
        lines.append(f"**Work Item ID:** {ctx.work_item_id}")
    if ctx.work_item_ref:
        lines.append(f"**Work Item Ref:** {ctx.work_item_ref}")
    if ctx.stage:
        lines.append(f"**Stage:** {ctx.stage}")
    if ctx.step:
        lines.append(f"**Step:** {ctx.step}")

    lines.append("")

    if ctx.detail:
        lines.extend(["### Detail", "", ctx.detail])
    else:
        lines.extend(["### Detail", "", "_No additional detail provided._"])

    return "\n".join(lines)


def create_github_alert(
    title: str,
    body: str,
    labels: list[str] | None = None,
) -> bool:
    """Create a GitHub issue alert via the gh CLI.

    Args:
        title: Issue title.
        body: Markdown issue body.
        labels: Optional list of labels to apply.

    Returns:
        True if the issue was created successfully, False otherwise.

    """
    cmd: list[str] = [
        "gh",
        "issue",
        "create",
        "--title",
        title,
        "--body",
        body,
    ]

    if labels:
        cmd.extend(["--label", ",".join(labels)])

    def _gh(argv: list[str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            argv, capture_output=True, text=True, timeout=30, check=False
        )

    try:
        result = _gh(cmd)
        if result.returncode != 0 and labels and "label" in result.stderr.lower():
            # A repository without these labels refuses the whole issue.
            # The alert matters more than its labels, so file it bare.
            logger.warning(
                "gh refused labels %s (%s); filing the alert without them",
                labels,
                result.stderr.strip(),
            )
            result = _gh(cmd[: cmd.index("--label")])
        if result.returncode != 0:
            logger.error(
                "gh issue create failed (rc=%d): %s",
                result.returncode,
                result.stderr.strip(),
            )
            return False
        logger.info("GitHub issue created: %s", result.stdout.strip())
        return True
    except FileNotFoundError:
        logger.error("gh CLI not found. Install GitHub CLI to use alerts.")
        return False
    except subprocess.TimeoutExpired:
        logger.error("gh issue create timed out after 30s.")
        return False


def _post(url: str, payload: dict[str, str]) -> bool:
    """POST ``payload`` as JSON to a validated, address-pinned webhook."""
    try:
        pinned = validate_webhook_url(url)
    except WebhookURLError as exc:
        logger.error("Webhook URL rejected: %s", exc)
        return False
    parsed = urlparse(url)
    # curl resolves the hostname itself, so without this a rebinding DNS
    # server can answer the check with a public address and the request
    # with a private one. --resolve keeps the hostname for TLS and Host
    # and connects to the address that passed.
    if ":" in pinned:
        pinned = f"[{pinned}]"
    resolve_pin = f"{parsed.hostname}:{parsed.port or 443}:{pinned}"

    # --fail makes an HTTP error status a nonzero exit: a revoked webhook
    # answers 404 and curl would otherwise exit 0. The URL goes in on
    # stdin through --config because its path is the credential, and
    # argv is visible to every local user.
    cmd: list[str] = [
        "curl",
        "-s",
        "-S",
        "--fail",
        "--config",
        "-",
        "-X",
        "POST",
        "-H",
        "Content-Type: application/json",
        "-d",
        json.dumps(payload),
        "--resolve",
        resolve_pin,
    ]
    escaped = url.replace("\\", "\\\\").replace('"', '\\"')

    try:
        result = subprocess.run(
            cmd,
            input=f'url = "{escaped}"\n',
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if result.returncode != 0:
            logger.error(
                "Webhook POST failed (rc=%d): %s",
                result.returncode,
                result.stderr.strip(),
            )
            return False
        logger.info("Webhook sent to %s", parsed.hostname)
        return True
    except FileNotFoundError:
        logger.error("curl not found. Cannot send webhook.")
        return False
    except subprocess.TimeoutExpired:
        logger.error("Webhook POST timed out after 15s.")
        return False


def _chat_payload(webhook_format: str, text: str) -> dict[str, str] | None:
    """Wrap *text* in the Slack or Discord message field, else return None."""
    if webhook_format == "slack":
        return {"text": text}
    if webhook_format == "discord":
        return {"content": text}
    return None


def send_webhook(
    url: str,
    event: AlertEvent,
    detail: str = "",
    webhook_format: str = "generic",
    source: str = "herald",
) -> bool:
    """Send a webhook notification via curl.

    Args:
        url: Webhook URL to POST to.
        event: The alert event type.
        detail: Human-readable description of what happened.
        webhook_format: One of "slack", "discord", or "generic".
        source: Label prefix for the notification (default "herald").

    Returns:
        True if the webhook was sent successfully, False otherwise.

    """
    prefix = f"[{source}] {event.value}"
    message = f"{prefix}: {detail}" if detail else prefix
    payload = _chat_payload(webhook_format, message) or {
        "event": event.value,
        "detail": detail,
        "source": source,
    }
    return _post(url, payload)


def send_text(
    url: str,
    message: str,
    webhook_format: str = "slack",
    source: str = "herald",
) -> bool:
    """Send a plain message that is not one of the alert events.

    The alert events are pinned to egregore's alert flags, so a message
    such as a release countdown goes through here instead of adding one.
    """
    text = f"[{source}] {message}"
    payload = _chat_payload(webhook_format, text) or {
        "detail": message,
        "source": source,
    }
    return _post(url, payload)


def alert(
    event: AlertEvent,
    overseer_method: str = "github-repo-owner",
    webhook_url: str | None = None,
    webhook_format: str = "generic",
    ctx: AlertContext | None = None,
) -> bool:
    """Send alerts via GitHub issues and/or webhooks.

    Dispatches to create_github_alert and/or send_webhook depending
    on the configured overseer method and webhook URL.

    Args:
        event: The alert event type.
        overseer_method: How to notify. "github-repo-owner" creates
            a GitHub issue.
        webhook_url: Webhook URL for additional notification.
        webhook_format: Webhook payload format ("slack", "discord",
            or "generic").
        ctx: AlertContext with shared parameters, including the
            ``source`` label prefix. Defaults to an empty context.

    Returns:
        True if at least one notification was sent successfully.

    """
    if ctx is None:
        ctx = AlertContext()
    source = ctx.source

    success = False

    body = build_issue_body(
        event=event,
        ctx=ctx,
        source=source,
    )

    if overseer_method == "github-repo-owner":
        title = f"[{source}] {event.value}"
        if ctx.work_item_id:
            title = f"[{source}] {event.value} - {ctx.work_item_id}"
        labels = [source, event.value]
        if create_github_alert(title=title, body=body, labels=labels):
            success = True

    if webhook_url:
        if send_webhook(
            url=webhook_url,
            event=event,
            detail=ctx.detail,
            webhook_format=webhook_format,
            source=source,
        ):
            success = True

    return success
