#!/usr/bin/env python3
"""Egregore notification compatibility shim.

Re-exports the notification API from the herald plugin when
available. When herald is not installed, provides stub
implementations that log warnings and return safe defaults,
following ADR-0001 (Plugin Dependency Isolation).

All public names are preserved for backward compatibility:

- AlertEvent, AlertContext
- WebhookURLError
- validate_webhook_url, build_issue_body
- create_github_alert, send_webhook, alert

Additionally provides config_alert() which gates dispatch
on AlertsConfig flags so the orchestrator can call a single
function without checking config itself.

The orchestrator alerts the overseer through the command line::

    python3 scripts/notify.py --event pipeline_failure --item wrk_001 --step execute

It reads ``.egregore/config.json`` and prints the alert it would send.
Nothing is posted to GitHub or a webhook unless the environment sets
``EGREGORE_ALERTS_SEND=1``.
"""

from __future__ import annotations

import argparse
import enum
import importlib.util
import json
import logging
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import AlertsConfig, OverseerConfig, load_config

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vendored_leyline_sibling_plugins import (  # noqa: E402 - after sys.path setup
    sibling_plugin_dir,
)

logger = logging.getLogger(__name__)

_HERALD_AVAILABLE = False


def _find_herald_notify_path(anchor: Path = Path(__file__)) -> Path:
    """Locate herald's notify.py: the env override, else the sibling plugin.

    The sibling is looked up both beside this plugin (the repository) and
    as the newest version in the plugin cache, where three parents up from
    this file is ``cache/<market>/egregore`` and holds no herald. When
    herald is absent the repository-layout path is returned; it does not
    exist, so loading fails and notifications stay off.
    """
    env_override = os.getenv("HERALD_NOTIFY_PATH")
    if env_override:
        return Path(env_override)
    herald = sibling_plugin_dir(anchor, "herald")
    if herald is None:
        herald = anchor.resolve().parent.parent.parent / "herald"
    return herald / "scripts" / "notify.py"


# Load herald's notify module from its known file path using
# importlib.util.spec_from_file_location (safe, no exec).
_herald_notify_path = _find_herald_notify_path()

try:
    _spec = importlib.util.spec_from_file_location(
        "_herald_notify", str(_herald_notify_path)
    )
    if _spec is None or _spec.loader is None:
        raise ImportError("spec_from_file_location returned None")

    _herald_mod = importlib.util.module_from_spec(_spec)
    # Registered before exec so herald's own dataclasses resolve their
    # module; unregistered again if exec fails, or the next importer
    # finds an empty module under this name.
    sys.modules["_herald_notify"] = _herald_mod
    try:
        _spec.loader.exec_module(_herald_mod)
    except BaseException:
        sys.modules.pop("_herald_notify", None)
        raise
    _HERALD_AVAILABLE = True
except (ImportError, OSError) as _exc:
    logger.warning(
        "Herald plugin not available (%s). Egregore notifications will be disabled.",
        _exc,
    )
    _herald_mod = None  # type: ignore[assignment]  # None is valid sentinel for absent module


# --- Herald-backed exports (when available) -------------------------

if _HERALD_AVAILABLE and _herald_mod is not None:
    AlertEvent: Any = _herald_mod.AlertEvent  # type: ignore[no-redef]  # conditional re-export from herald
    AlertContext: Any = _herald_mod.AlertContext  # type: ignore[no-redef]  # conditional re-export from herald
    WebhookURLError: Any = _herald_mod.WebhookURLError  # type: ignore[no-redef]  # conditional re-export from herald
    validate_webhook_url: Any = _herald_mod.validate_webhook_url  # type: ignore[no-redef]  # conditional re-export from herald
    create_github_alert: Any = _herald_mod.create_github_alert  # type: ignore[no-redef]  # conditional re-export from herald
    _herald_build_issue_body = _herald_mod.build_issue_body
    _herald_send_webhook = _herald_mod.send_webhook

# --- Stub fallbacks (when herald is absent) -------------------------

else:

    class AlertEvent(enum.Enum):  # type: ignore[no-redef]  # conditional stub when herald absent
        """Stub alert events when herald is absent."""

        CRASH = "crash"
        RATE_LIMIT = "rate_limit"
        PIPELINE_FAILURE = "pipeline_failure"
        COMPLETION = "completion"
        WATCHDOG_RELAUNCH = "watchdog_relaunch"

    @dataclass
    class AlertContext:  # type: ignore[no-redef]  # conditional stub when herald absent
        """Stub alert context when herald is absent."""

        work_item_id: str = ""
        work_item_ref: str = ""
        stage: str = ""
        step: str = ""
        detail: str = ""
        # herald's AlertContext carries this field, so a caller that sets
        # it must not raise only on the machines where herald is absent.
        source: str = "egregore"

    class WebhookURLError(ValueError):  # type: ignore[no-redef]  # conditional stub when herald absent
        """Stub error when herald is absent."""

    def validate_webhook_url(url: str) -> None:  # type: ignore[misc]  # conditional stub when herald absent
        """No-op when herald is absent."""
        _ = url

    def create_github_alert(  # type: ignore[misc]  # conditional stub when herald absent
        title: str,
        body: str,
        labels: list[str] | None = None,
    ) -> bool:
        """Warn that herald is absent and report the alert as not sent."""
        _ = title, body, labels
        logger.warning("Cannot create alert: herald plugin not installed")
        return False

    def _herald_build_issue_body(
        event: Any,
        ctx: Any,
        source: str = "herald",
    ) -> str:
        return ""

    def _herald_send_webhook(**kwargs: Any) -> bool:
        return False


# --- AlertEvent-to-AlertsConfig mapping ------------------------------

#: Maps each AlertEvent to the corresponding AlertsConfig flag name.
_EVENT_TO_CONFIG_FLAG: dict[str, str] = {
    "crash": "on_crash",
    "rate_limit": "on_rate_limit",
    "pipeline_failure": "on_pipeline_failure",
    "completion": "on_completion",
    "watchdog_relaunch": "on_watchdog_relaunch",
}


def _is_event_enabled(alerts_cfg: AlertsConfig, event: Any) -> bool:
    """Check whether *event* is enabled in the AlertsConfig.

    Unknown event values are allowed through (fail-open) so
    that new event types added to herald do not require an
    immediate config update in egregore.
    """
    flag = _EVENT_TO_CONFIG_FLAG.get(event.value)
    if flag is None:
        return True
    return bool(getattr(alerts_cfg, flag, True))


# --- Egregore wrappers (source defaults to "egregore") --------------


def _build_ctx(  # noqa: PLR0913, PLR0917 - mirrors AlertContext field order for positional callers
    ctx: Any | None,
    work_item_id: str,
    work_item_ref: str,
    stage: str,
    step: str,
    detail: str,
) -> Any:
    """Build an AlertContext from either an existing ctx or kwargs.

    If *ctx* is provided its fields take precedence, and individual
    kwargs are used as fallbacks.  Returns a fully-populated
    AlertContext suitable for passing to herald.
    """
    if ctx is not None:
        return ctx
    return AlertContext(
        work_item_id=work_item_id,
        work_item_ref=work_item_ref,
        stage=stage,
        step=step,
        detail=detail,
    )


def build_issue_body(  # noqa: PLR0913, PLR0917 - backward-compat wrapper: positional order is the published contract
    event: Any,
    ctx: Any | None = None,
    work_item_id: str = "",
    work_item_ref: str = "",
    stage: str = "",
    step: str = "",
    detail: str = "",
    source: str = "egregore",
) -> str:
    """Build a markdown body for a GitHub issue alert.

    Thin wrapper that defaults source to "egregore" for backward
    compatibility. Constructs an AlertContext from kwargs when
    *ctx* is not provided, then delegates to herald.
    Returns empty string when herald is absent.
    """
    if ctx is None:
        ctx = AlertContext(
            work_item_id=work_item_id,
            work_item_ref=work_item_ref,
            stage=stage,
            step=step,
            detail=detail,
        )
    return str(
        _herald_build_issue_body(
            event=event,
            ctx=ctx,
            source=source,
        )
    )


def send_webhook(
    url: str,
    event: Any,
    detail: str = "",
    webhook_format: str = "generic",
    source: str = "egregore",
) -> bool:
    """Send a webhook notification via curl.

    Thin wrapper that defaults source to "egregore" for backward
    compatibility. Returns False when herald is absent.
    """
    return bool(
        _herald_send_webhook(
            url=url,
            event=event,
            detail=detail,
            webhook_format=webhook_format,
            source=source,
        )
    )


def _build_alert_title(event: Any, ctx: Any, source: str) -> str:
    """Build the GitHub issue title for an alert event."""
    title = f"[{source}] {event.value}"
    if ctx.work_item_id:
        title = f"{title} - {ctx.work_item_id}"
    return title


def alert(  # noqa: PLR0913, PLR0917 - backward-compat wrapper: positional order is the published contract
    event: Any,
    overseer_method: str = "github-repo-owner",
    webhook_url: str | None = None,
    webhook_format: str = "generic",
    ctx: Any | None = None,
    work_item_id: str = "",
    work_item_ref: str = "",
    stage: str = "",
    step: str = "",
    detail: str = "",
    source: str = "egregore",
) -> bool:
    """Send egregore alerts via GitHub issues and/or webhooks.

    Composes ``build_issue_body``, ``create_github_alert``, and
    ``send_webhook`` (which delegate to herald when available).
    Returns False when herald is absent.
    """
    resolved_ctx = _build_ctx(
        ctx,
        work_item_id,
        work_item_ref,
        stage,
        step,
        detail,
    )

    success = False

    body = build_issue_body(event=event, ctx=resolved_ctx, source=source)

    if overseer_method == "github-repo-owner":
        title = _build_alert_title(event, resolved_ctx, source)
        labels = [source, event.value]
        if create_github_alert(title=title, body=body, labels=labels):
            success = True

    if webhook_url:
        if send_webhook(
            url=webhook_url,
            event=event,
            detail=resolved_ctx.detail,
            webhook_format=webhook_format,
            source=source,
        ):
            success = True

    return success


def config_alert(  # noqa: PLR0913, PLR0917 - config-aware entry point: positional order is the published contract
    event: Any,
    alerts_cfg: AlertsConfig,
    overseer_cfg: OverseerConfig,
    ctx: Any | None = None,
    work_item_id: str = "",
    work_item_ref: str = "",
    stage: str = "",
    step: str = "",
    detail: str = "",
    source: str = "egregore",
) -> bool:
    """Config-aware alert dispatch.

    Checks ``alerts_cfg`` to decide whether *event* should fire,
    then uses ``overseer_cfg`` to route the notification through
    herald.  This is the recommended entry point for the
    orchestrator and watchdog.

    Returns True if at least one notification was delivered,
    False if the event was suppressed or delivery failed.
    """
    if not _is_event_enabled(alerts_cfg, event):
        logger.debug(
            "Alert suppressed by config: %s (flag %s is off)",
            event.value,
            _EVENT_TO_CONFIG_FLAG.get(event.value, "?"),
        )
        return False

    return alert(
        event=event,
        overseer_method=overseer_cfg.method,
        webhook_url=overseer_cfg.webhook_url,
        webhook_format=overseer_cfg.webhook_format,
        ctx=ctx,
        work_item_id=work_item_id,
        work_item_ref=work_item_ref,
        stage=stage,
        step=step,
        detail=detail,
        source=source,
    )


#: The environment variable that turns the command line from a dry run
#: into a real delivery. Anything other than "1" leaves it a dry run.
SEND_ENV = "EGREGORE_ALERTS_SEND"


def main(argv: Sequence[str] | None = None) -> int:
    """Print the alert for one event, and deliver it only when opted in."""
    parser = argparse.ArgumentParser(description="Alert the egregore overseer")
    parser.add_argument(
        "--event", required=True, choices=sorted(e.value for e in AlertEvent)
    )
    parser.add_argument("--config", type=Path, default=Path(".egregore/config.json"))
    parser.add_argument("--item", default="")
    parser.add_argument("--ref", default="")
    parser.add_argument("--stage", default="")
    parser.add_argument("--step", default="")
    parser.add_argument("--detail", default="")
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    event = AlertEvent(args.event)
    ctx = AlertContext(
        work_item_id=args.item,
        work_item_ref=args.ref,
        stage=args.stage,
        step=args.step,
        detail=args.detail,
    )
    report: dict[str, Any] = {
        "event": event.value,
        "title": _build_alert_title(event, ctx, "egregore"),
        "method": cfg.overseer.method,
        "webhook": bool(cfg.overseer.webhook_url),
        "enabled_by_config": _is_event_enabled(cfg.alerts, event),
        "sent": False,
    }
    rc = 0
    if os.environ.get(SEND_ENV) != "1":
        report["reason"] = f"dry run: set {SEND_ENV}=1 to deliver"
    elif not report["enabled_by_config"]:
        report["reason"] = "suppressed by config.alerts"
    else:
        report["sent"] = config_alert(event, cfg.alerts, cfg.overseer, ctx=ctx)
        if not report["sent"]:
            report["reason"] = "delivery failed; see the log on stderr"
            rc = 1
    print(json.dumps(report, indent=2))
    return rc


__all__ = [
    "SEND_ENV",
    "AlertContext",
    "AlertEvent",
    "WebhookURLError",
    "_build_alert_title",
    "alert",
    "build_issue_body",
    "config_alert",
    "create_github_alert",
    "send_webhook",
    "main",
    "validate_webhook_url",
]


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    sys.exit(main())
