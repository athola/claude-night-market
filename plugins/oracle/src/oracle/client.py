"""Lightweight HTTP client for the oracle inference daemon.

Runs on Python 3.9. Uses only stdlib http.client, so the scheme is fixed
to plain HTTP against the localhost daemon by construction.
"""

from __future__ import annotations

import http.client
import json
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

# A connection that fails, times out, or returns a malformed reply. Timeouts
# and refusals are OSError subclasses; HTTPException covers a bad status line.
_OFFLINE = (OSError, http.client.HTTPException)

# Redirects are not followed, so a 3xx counts as a failure alongside 4xx/5xx.
# The daemon listens on loopback only; the base URL is built from this.
_DAEMON_HOST = "127.0.0.1"
_FIRST_NON_SUCCESS = 300


class OracleClient:
    """Client for the oracle inference daemon."""

    def __init__(self, port_file: Path, timeout: float = 5.0) -> None:
        """Initialise the client with a port file path and optional timeout."""
        self._port_file = port_file
        self._timeout = timeout
        self._base_url: str | None = None

    def _resolve_url(self) -> str | None:
        """Read port file and return base URL."""
        if self._base_url is not None:
            return self._base_url
        try:
            if not self._port_file.exists():
                return None
            port = int(self._port_file.read_text().strip())
            self._base_url = f"http://{_DAEMON_HOST}:{port}"
            return self._base_url
        except (OSError, ValueError):
            return None

    def _send(
        self,
        base: str,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes]:
        """Send one request to the daemon and return (status, body).

        Redirects are not followed: a 3xx comes back as its own status.
        """
        conn = http.client.HTTPConnection(
            _DAEMON_HOST, urlsplit(base).port, timeout=self._timeout
        )
        try:
            conn.request(method, path, body=body, headers=headers or {})
            resp = conn.getresponse()
            return resp.status, resp.read()
        finally:
            conn.close()

    def is_available(self) -> bool:
        """Check if daemon is running and healthy."""
        base = self._resolve_url()
        if base is None:
            return False
        try:
            status, raw = self._send(base, "GET", "/health")
            if status >= _FIRST_NON_SUCCESS:
                # An error status means the daemon is not usable: clear the
                # cache and report it unavailable, as for a refused connection.
                self._base_url = None
                return False
            data: Any = json.loads(raw)
            return bool(data.get("status") == "ok")
        except (*_OFFLINE, json.JSONDecodeError):
            self._base_url = None
            return False

    def infer(self, model: str, features: dict) -> float | None:
        """Send features to daemon. Returns score or None on failure."""
        base = self._resolve_url()
        if base is None:
            return None
        try:
            body = json.dumps({"model": model, "features": features}).encode()
            status, raw = self._send(
                base,
                "POST",
                "/infer",
                body=body,
                headers={"Content-Type": "application/json"},
            )
            if status >= _FIRST_NON_SUCCESS:
                # The daemon answered; a 400/404 is a bad request, not an outage.
                return None
            data = json.loads(raw)
            if "score" in data:
                return float(data["score"])
            return None
        except (*_OFFLINE, json.JSONDecodeError, ValueError):
            self._base_url = None
            return None
