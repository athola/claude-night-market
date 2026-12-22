"""Test suite for version_fetcher module.

Following BDD principles with Given/When/Then structure.

The network boundary is ``http.client.HTTPSConnection``. Tests replace it
with ``FakeHTTPS``, so URL building, header assembly, status
classification and JSON parsing all run for real.
"""

from __future__ import annotations

import http.client
import json
import socket
import threading
from dataclasses import dataclass, field
from unittest.mock import patch

import pytest

import version_fetcher
from version_fetcher import (
    fetch_github_action_version,
    fetch_npm_latest_version,
    fetch_pypi_latest_version,
    get_default_action_versions,
    get_latest_action_versions,
    get_tool_versions,
)


@dataclass
class _Reply:
    status: int = 200
    reason: str = "OK"
    body: bytes = b"{}"
    closed: int = 0

    def read(self) -> bytes:
        return self.body

    def __enter__(self) -> _Reply:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.closed += 1


@dataclass
class FakeHTTPS:
    """Stand-in for ``http.client.HTTPSConnection`` that records traffic.

    ``connect`` takes the place of the class. Each request is recorded as
    a dict with host, tunnel, timeout, method, path and headers. ``host`` is
    what the connection dials and ``tunnel`` what a proxy is asked for.
    """

    reply: _Reply = field(default_factory=_Reply)
    error: BaseException | None = None
    requests: list[dict] = field(default_factory=list)
    opened: int = 0
    connections_closed: int = 0

    @property
    def closed(self) -> int:
        """Count what was closed: the reply once read, or a failed connection."""
        return self.connections_closed + self.reply.closed

    def respond(self, payload: object, status: int = 200, reason: str = "OK"):
        """Answer every later request with ``payload`` as JSON."""
        self.reply = _Reply(status, reason, json.dumps(payload).encode())

    def connect(self, host: str, timeout: float | None = None) -> _FakeConn:
        """Open a fake connection, as ``HTTPSConnection(host, timeout=)`` does."""
        self.opened += 1
        return _FakeConn(self, host, timeout)


class _FakeConn:
    sock = None
    tunnel: str | None = None

    def __init__(self, fake: FakeHTTPS, host: str, timeout: float | None):
        self._fake = fake
        self._host = host
        self._timeout = timeout

    def set_debuglevel(self, level):
        del level

    def set_tunnel(self, host, port=None, headers=None):
        del port, headers
        self.tunnel = host

    def request(self, method, path, body=None, headers=None, **_kwargs):
        self._fake.requests.append(
            {
                "host": self._host,
                "tunnel": self.tunnel,
                "timeout": self._timeout,
                "method": method,
                "path": path,
                "headers": dict(headers or {}),
            }
        )
        if self._fake.error is not None:
            raise self._fake.error

    def getresponse(self) -> _Reply:
        return self._fake.reply

    def close(self) -> None:
        self._fake.connections_closed += 1


@pytest.fixture
def https(monkeypatch) -> FakeHTTPS:
    """Replace the TLS connection class with a recording fake."""
    fake = FakeHTTPS()

    # A subclass, because urllib's HTTPSHandler reads defaults off the class.
    class Connection(http.client.HTTPSConnection):
        def __new__(cls, host, timeout=None, **_tls):
            return fake.connect(host, timeout)

    monkeypatch.setattr(version_fetcher.http.client, "HTTPSConnection", Connection)
    return fake


@pytest.fixture(autouse=True)
def _no_ambient_proxy(monkeypatch):
    """Drop the machine's own proxy settings, which would change the host dialed."""
    for name in ("https_proxy", "HTTPS_PROXY", "no_proxy", "NO_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def _cold_version_caches():
    """Each test starts with empty lru_caches.

    The fetchers cache by argument for the whole process, so without this
    a test that looks up an action another test already fetched reads the
    earlier test's mocked answer and passes or fails by run order.
    """
    for fetcher in (
        fetch_github_action_version,
        fetch_pypi_latest_version,
        fetch_npm_latest_version,
    ):
        fetcher.cache_clear()
    yield


@pytest.mark.unit
class TestFetchGitHubActionVersion:
    """Test GitHub Action version fetching behavior."""

    def test_fetch_github_action_version_returns_major_version(self, https):
        """Given a GitHub action, when fetching version, then returns major version."""
        # Given
        https.respond({"tag_name": "v4.1.2"})

        # When
        version = fetch_github_action_version("actions/checkout")

        # Then
        assert version == "v4"

    def test_fetch_github_action_version_handles_simple_tag(self, https):
        """Given a simple tag without dots, when fetching version, then returns tag as-is."""
        # Given
        https.respond({"tag_name": "stable"})

        # When
        version = fetch_github_action_version("dtolnay/rust-toolchain")

        # Then
        assert version == "stable"

    def test_fetch_github_action_version_returns_none_on_error(self, https):
        """Given a network error, when fetching version, then returns None."""
        # Given
        https.error = ConnectionRefusedError("Network error")

        # When
        version = fetch_github_action_version("actions/nonexistent")

        # Then
        assert version is None
        assert https.closed == https.opened == 1

    def test_fetch_github_action_version_returns_none_on_timeout(self, https):
        """Given the request times out, when fetching version, then returns None."""
        # Given
        https.error = TimeoutError("timed out")

        # When / Then
        assert fetch_github_action_version("actions/checkout") is None

    def test_fetch_github_action_version_returns_none_on_protocol_error(self, https):
        """Given a malformed HTTP answer, when fetching version, then returns None."""
        # Given
        https.error = http.client.RemoteDisconnected("closed without response")

        # When / Then
        assert fetch_github_action_version("actions/checkout") is None

    @pytest.mark.parametrize(
        ("status", "reason"),
        [(404, "Not Found"), (403, "rate limit exceeded"), (503, "Unavailable")],
    )
    def test_fetch_github_action_version_returns_none_on_error_status(
        self, https, capsys, status, reason
    ):
        """Given a 4xx or 5xx, when fetching version, then returns None and warns.

        The body would parse as a release, so only the status check stops it.
        """
        # Given
        https.respond({"tag_name": "v9.9.9"}, status=status, reason=reason)

        # When
        version = fetch_github_action_version("actions/checkout")

        # Then
        assert version is None
        assert f"HTTP Error {status}: {reason}" in capsys.readouterr().out
        assert https.closed == 1

    def test_fetch_github_action_version_does_not_follow_redirect(self, https):
        """Given a 301 for a renamed repo, when fetching version, then returns None.

        The fetch makes one request and does not chase the Location.
        """
        # Given
        https.respond(
            {"url": "https://api.github.com/repositories/1"},
            status=301,
            reason="Moved Permanently",
        )

        # When
        version = fetch_github_action_version("old-owner/repo")

        # Then
        assert version is None
        assert len(https.requests) == 1

    def test_fetch_github_action_version_returns_none_on_non_json(self, https):
        """Given a 200 with a non-JSON body, when fetching version, then returns None."""
        # Given
        https.reply = _Reply(200, "OK", b"<html>maintenance</html>")

        # When / Then
        assert fetch_github_action_version("actions/checkout") is None

    def test_fetch_github_action_version_caches_results(self, https):
        """Given multiple calls for same action, when fetching version, then uses cache."""
        # Given
        https.respond({"tag_name": "v4.0.0"})

        # Clear cache first
        fetch_github_action_version.cache_clear()

        # When
        version1 = fetch_github_action_version("actions/checkout")
        version2 = fetch_github_action_version("actions/checkout")

        # Then
        assert version1 == version2
        # Should only reach the network once due to caching
        assert len(https.requests) == 1

    def test_fetch_github_action_version_constructs_correct_url(self, https):
        """Given an action name, when fetching version, then constructs correct API URL."""
        # Given
        https.respond({"tag_name": "v2.0.0"})

        # When
        fetch_github_action_version.cache_clear()
        fetch_github_action_version("owner/repo")

        # Then
        (sent,) = https.requests
        assert sent["host"] == "api.github.com"
        assert sent["method"] == "GET"
        assert sent["path"] == "/repos/owner/repo/releases/latest"
        assert sent["timeout"] == 5
        assert https.closed == 1

    def test_fetch_github_action_version_sends_accept_and_user_agent(self, https):
        """Given a fetch, then the v3 Accept header and a User-Agent are sent.

        GitHub's API rejects a request without a User-Agent, and
        http.client adds none of its own.
        """
        # Given
        https.respond({"tag_name": "v2.0.0"})

        # When
        fetch_github_action_version("owner/repo")

        # Then
        headers = https.requests[0]["headers"]
        assert headers["Accept"] == "application/vnd.github.v3+json"
        assert headers["User-Agent"].startswith("Python-urllib/")


@pytest.mark.unit
class TestProxy:
    """The environment's proxy settings apply, as they do for pip and curl."""

    def test_https_proxy_is_asked_for_a_tunnel(self, monkeypatch):
        """Given HTTPS_PROXY, when fetching, then the proxy gets a CONNECT."""
        # Given a proxy that records one request and refuses it
        received: list[bytes] = []
        listener = socket.create_server(("127.0.0.1", 0))
        listener.settimeout(10)

        def serve_once() -> None:
            conn, _ = listener.accept()
            with conn:
                received.append(conn.recv(4096))
                conn.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")

        proxy = threading.Thread(target=serve_once, daemon=True)
        proxy.start()
        port = listener.getsockname()[1]
        monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{port}")

        # When
        version = fetch_pypi_latest_version("ruff")
        proxy.join(timeout=2)
        listener.close()

        # Then
        assert version is None
        assert received
        assert received[0].startswith(b"CONNECT pypi.org:443 ")

    def test_a_host_in_no_proxy_is_dialed_directly(self, https, monkeypatch):
        """Given NO_PROXY names the host, when fetching, then no tunnel is used."""
        # Given
        https.respond({"info": {"version": "1.0"}, "version": "2.0"})
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy.example:3128")
        monkeypatch.setenv("NO_PROXY", "pypi.org")

        # When
        fetch_pypi_latest_version("ruff")
        fetch_npm_latest_version("vite")

        # Then
        assert [(r["host"], r["tunnel"]) for r in https.requests] == [
            ("pypi.org", None),
            ("proxy.example:3128", "registry.npmjs.org"),
        ]


@pytest.mark.unit
class TestGetDefaultActionVersions:
    """Test default action versions behavior."""

    def test_get_default_action_versions_returns_dict(self):
        """When getting default action versions, then returns dictionary."""
        # When
        versions = get_default_action_versions()

        # Then
        assert isinstance(versions, dict)
        assert len(versions) > 0

    def test_get_default_action_versions_includes_common_actions(self):
        """When getting default action versions, then includes common actions."""
        # When
        versions = get_default_action_versions()

        # Then
        expected_actions = [
            "actions/checkout",
            "actions/setup-python",
            "actions/setup-node",
            "dtolnay/rust-toolchain",
        ]
        for action in expected_actions:
            assert action in versions

    def test_get_default_action_versions_has_valid_versions(self):
        """When getting default action versions, then all versions are non-empty strings."""
        # When
        versions = get_default_action_versions()

        # Then
        for _action, version in versions.items():
            assert isinstance(version, str)
            assert len(version) > 0


@pytest.mark.unit
class TestGetLatestActionVersions:
    """Test latest action versions behavior."""

    @patch("version_fetcher.fetch_github_action_version")
    def test_get_latest_action_versions_fetches_all_actions(self, mock_fetch):
        """When getting latest versions, then fetches all known actions."""
        # Given
        mock_fetch.return_value = "v4"

        # When
        versions = get_latest_action_versions()

        # Then
        assert len(versions) > 0
        assert mock_fetch.call_count >= len(versions)

    @patch("version_fetcher.fetch_github_action_version")
    def test_get_latest_action_versions_falls_back_to_defaults(self, mock_fetch):
        """Given fetch failures, when getting latest versions, then uses defaults."""
        # Given
        mock_fetch.return_value = None  # Simulate fetch failure

        # When
        versions = get_latest_action_versions()

        # Then
        defaults = get_default_action_versions()
        for action in defaults:
            assert action in versions
            assert versions[action] == defaults[action]

    @patch("version_fetcher.fetch_github_action_version")
    def test_get_latest_action_versions_uses_fetched_when_available(self, mock_fetch):
        """Given successful fetches, when getting latest versions, then uses fetched versions."""
        # Given
        mock_fetch.return_value = "v5"

        # When
        versions = get_latest_action_versions()

        # Then
        # All fetched versions should be v5
        for version in versions.values():
            assert version == "v5"

    def test_get_latest_action_versions_refetches_when_cache_disabled(self, https):
        """Given a warm cache, use_cache=False goes back to the network."""
        # Given
        https.respond({"tag_name": "v9.0.0"})
        actions = len(get_default_action_versions())

        # When
        get_latest_action_versions()
        get_latest_action_versions()
        calls_with_cache = len(https.requests)
        versions = get_latest_action_versions(use_cache=False)

        # Then
        assert calls_with_cache == actions
        assert len(https.requests) == 2 * actions
        assert set(versions.values()) == {"v9"}


@pytest.mark.unit
class TestFetchPyPILatestVersion:
    """Test PyPI version fetching behavior."""

    def test_fetch_pypi_latest_version_returns_version(self, https):
        """Given a PyPI package, when fetching version, then returns version string."""
        # Given
        https.respond({"info": {"version": "1.2.3"}})

        # When
        version = fetch_pypi_latest_version("pytest")

        # Then
        assert version == "1.2.3"

    def test_fetch_pypi_latest_version_returns_none_on_error(self, https):
        """Given a network error, when fetching PyPI version, then returns None."""
        # Given
        https.error = OSError("Network error")

        # When
        version = fetch_pypi_latest_version("nonexistent-package")

        # Then
        assert version is None

    @pytest.mark.parametrize("status", [301, 404, 500])
    def test_fetch_pypi_latest_version_returns_none_on_non_2xx(self, https, status):
        """Given a redirect, 4xx or 5xx, when fetching PyPI version, then returns None."""
        # Given
        https.respond({"info": {"version": "9.9.9"}}, status=status, reason="x")

        # When / Then
        assert fetch_pypi_latest_version("pytest") is None
        assert https.closed == 1

    def test_fetch_pypi_latest_version_returns_none_on_missing_field(self, https):
        """Given a 200 without info.version, when fetching, then returns None."""
        # Given
        https.respond({"info": {}})

        # When / Then
        assert fetch_pypi_latest_version("pytest") is None

    def test_fetch_pypi_latest_version_constructs_correct_url(self, https):
        """Given a package name, when fetching PyPI version, then constructs correct URL."""
        # Given
        https.respond({"info": {"version": "1.0.0"}})

        # When
        fetch_pypi_latest_version.cache_clear()
        fetch_pypi_latest_version("mypackage")

        # Then
        (sent,) = https.requests
        assert (sent["host"], sent["path"]) == ("pypi.org", "/pypi/mypackage/json")
        assert sent["timeout"] == 5
        assert sent["headers"]["User-Agent"].startswith("Python-urllib/")

    def test_fetch_pypi_latest_version_caches_results(self, https):
        """Given multiple calls for same package, when fetching version, then uses cache."""
        # Given
        https.respond({"info": {"version": "1.0.0"}})

        # Clear cache first
        fetch_pypi_latest_version.cache_clear()

        # When
        version1 = fetch_pypi_latest_version("pytest")
        version2 = fetch_pypi_latest_version("pytest")

        # Then
        assert version1 == version2
        assert len(https.requests) == 1


@pytest.mark.unit
class TestFetchNPMLatestVersion:
    """Test npm version fetching behavior."""

    def test_fetch_npm_latest_version_returns_version(self, https):
        """Given an npm package, when fetching version, then returns version string."""
        # Given
        https.respond({"version": "5.0.0"})

        # When
        version = fetch_npm_latest_version("typescript")

        # Then
        assert version == "5.0.0"

    def test_fetch_npm_latest_version_returns_none_on_error(self, https):
        """Given a network error, when fetching npm version, then returns None."""
        # Given
        https.error = OSError("Network error")

        # When
        version = fetch_npm_latest_version("nonexistent-package")

        # Then
        assert version is None

    @pytest.mark.parametrize("status", [302, 404, 502])
    def test_fetch_npm_latest_version_returns_none_on_non_2xx(self, https, status):
        """Given a redirect, 4xx or 5xx, when fetching npm version, then returns None."""
        # Given
        https.respond({"version": "9.9.9"}, status=status, reason="x")

        # When / Then
        assert fetch_npm_latest_version("typescript") is None
        assert https.closed == 1

    def test_fetch_npm_latest_version_constructs_correct_url(self, https):
        """Given a package name, when fetching npm version, then constructs correct URL."""
        # Given
        https.respond({"version": "1.0.0"})

        # When
        fetch_npm_latest_version.cache_clear()
        fetch_npm_latest_version("vite")

        # Then
        (sent,) = https.requests
        assert (sent["host"], sent["path"]) == ("registry.npmjs.org", "/vite/latest")
        assert sent["timeout"] == 5

    def test_fetch_npm_latest_version_caches_results(self, https):
        """Given multiple calls for same package, when fetching version, then uses cache."""
        # Given
        https.respond({"version": "1.0.0"})

        # Clear cache first
        fetch_npm_latest_version.cache_clear()

        # When
        version1 = fetch_npm_latest_version("typescript")
        version2 = fetch_npm_latest_version("typescript")

        # Then
        assert version1 == version2
        assert len(https.requests) == 1


@pytest.mark.unit
class TestGetToolVersions:
    """Test tool versions retrieval behavior."""

    @patch("version_fetcher.fetch_pypi_latest_version")
    def test_get_tool_versions_python(self, mock_fetch):
        """Given 'python' language, when getting tool versions, then fetches Python tools."""
        # Given
        mock_fetch.return_value = "1.0.0"

        # When
        versions = get_tool_versions("python")

        # Then
        expected_tools = ["ruff", "mypy", "pytest"]
        for tool in expected_tools:
            assert tool in versions

    @patch("version_fetcher.fetch_npm_latest_version")
    def test_get_tool_versions_typescript(self, mock_fetch):
        """Given 'typescript' language, when getting tool versions, then fetches TS tools."""
        # Given
        mock_fetch.return_value = "5.0.0"

        # When
        versions = get_tool_versions("typescript")

        # Then
        expected_tools = ["typescript", "vite", "eslint"]
        for tool in expected_tools:
            assert tool in versions

    def test_get_tool_versions_rust(self):
        """Given 'rust' language, when getting tool versions, then returns empty dict."""
        # When
        versions = get_tool_versions("rust")

        # Then
        # Rust tools not fetched from registries (handled by Cargo)
        assert versions == {}

    @patch("version_fetcher.fetch_pypi_latest_version")
    def test_get_tool_versions_uses_fallback_on_failure(self, mock_fetch):
        """Given fetch failures, when getting tool versions, then uses fallback versions."""
        # Given
        mock_fetch.return_value = None

        # When
        versions = get_tool_versions("python")

        # Then
        # Should have fallback versions
        assert "ruff" in versions
        assert versions["ruff"] is not None

    def test_get_tool_versions_unknown_language(self):
        """Given unknown language, when getting tool versions, then returns empty dict."""
        # When
        versions = get_tool_versions("unknown")

        # Then
        assert versions == {}


@pytest.mark.bdd
class TestVersionFetcherBehavior:
    """BDD-style tests for version fetcher workflows."""

    def test_scenario_fetch_latest_github_action_version(self, https):
        """Fake the GitHub releases API and assert ``v4.2.1`` is collapsed to ``v4``."""
        # Given
        https.respond({"tag_name": "v4.2.1"})

        # When
        fetch_github_action_version.cache_clear()
        version = fetch_github_action_version("actions/checkout")

        # Then
        assert version == "v4"

    @patch("version_fetcher.fetch_github_action_version")
    def test_scenario_get_all_latest_action_versions_with_fallback(self, mock_fetch):
        """Scenario: Getting all latest action versions with fallback.

        Given some GitHub Actions are available
        And some fail to fetch
        When I get latest action versions
        Then it should return versions for all actions
        And use defaults for failed fetches
        """

        # Given
        def fetch_side_effect(action):
            if "checkout" in action:
                return "v4"
            return None  # Fail for others

        mock_fetch.side_effect = fetch_side_effect

        # When
        versions = get_latest_action_versions()

        # Then
        assert "actions/checkout" in versions
        assert versions["actions/checkout"] == "v4"
        # Others should have defaults
        defaults = get_default_action_versions()
        for action in defaults:
            assert action in versions
            assert versions[action] is not None

    @patch("version_fetcher.fetch_pypi_latest_version")
    def test_scenario_get_python_tool_versions(self, mock_pypi, https):
        """Scenario: Getting latest Python tool versions.

        Given Python development tools exist in PyPI
        When I get tool versions for Python
        Then it should fetch latest versions from PyPI
        And return a dictionary of tool versions
        """
        # Given
        mock_pypi.return_value = "8.0.0"

        # When
        versions = get_tool_versions("python")

        # Then
        assert "pytest" in versions
        assert "ruff" in versions
        assert "mypy" in versions
        assert all(v is not None for v in versions.values())
        assert https.requests == []
