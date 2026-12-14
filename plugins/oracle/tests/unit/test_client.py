"""Tests for the oracle HTTP client."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from oracle import client as client_module
from oracle.client import OracleClient


class _FakeResponse:
    def __init__(self, status: int, payload: bytes) -> None:
        self.status = status
        self._payload = payload

    def read(self) -> bytes:
        return self._payload


class _FakeNetwork:
    """Stand-in for http.client.HTTPConnection at the network boundary.

    ``reply`` is either ``(status, body_dict)`` or an exception to raise,
    or a callable returning one of those per request.
    """

    def __init__(self, reply: Any) -> None:
        self.reply = reply
        self.requests: list[dict[str, Any]] = []
        self.closed = 0

    def connection(self, host: str, port: int, timeout: float) -> _FakeConnection:
        return _FakeConnection(self, host, port, timeout)


class _FakeConnection:
    def __init__(self, net: _FakeNetwork, host: str, port: int, timeout: float) -> None:
        self._net = net
        self._record: dict[str, Any] = {"host": host, "port": port, "timeout": timeout}

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._record.update(method=method, path=path, body=body, headers=headers)
        self._net.requests.append(self._record)

    def getresponse(self) -> _FakeResponse:
        reply = self._net.reply
        if callable(reply):
            reply = reply()
        if isinstance(reply, BaseException):
            raise reply
        status, body = reply
        return _FakeResponse(status, json.dumps(body).encode())

    def close(self) -> None:
        self._net.closed += 1


@pytest.fixture
def network(monkeypatch: pytest.MonkeyPatch) -> Callable[[Any], _FakeNetwork]:
    def install(reply: Any) -> _FakeNetwork:
        net = _FakeNetwork(reply)
        monkeypatch.setattr(client_module.http.client, "HTTPConnection", net.connection)
        return net

    return install


class TestIsAvailable:
    """
    Feature: Daemon availability check

    As a plugin using the oracle client
    I want to know if the inference daemon is reachable
    So that I can degrade gracefully when it is not
    """

    @pytest.mark.unit
    def test_returns_true_when_daemon_healthy(self, tmp_path: Path, network):
        """
        Scenario: Daemon is running and healthy
        Given a port file exists and /health returns status ok
        When is_available is called
        Then it returns True
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        net = network((200, {"status": "ok"}))

        assert client.is_available() is True
        assert net.requests == [
            {
                "host": "127.0.0.1",
                "port": 18080,
                "timeout": 5.0,
                "method": "GET",
                "path": "/health",
                "body": None,
                "headers": {},
            }
        ]
        assert net.closed == 1

    @pytest.mark.unit
    def test_returns_false_when_no_port_file(self, tmp_path: Path, network):
        """
        Scenario: Port file does not exist
        Given no port file on disk
        When is_available is called
        Then it returns False without attempting a network call
        """
        client = OracleClient(port_file=tmp_path / "missing.port")

        net = network((200, {"status": "ok"}))
        result = client.is_available()

        assert result is False
        assert net.requests == []

    @pytest.mark.unit
    def test_returns_false_when_health_status_not_ok(self, tmp_path: Path, network):
        """
        Scenario: Daemon responds but reports unhealthy status
        Given a port file exists and /health returns status not ok
        When is_available is called
        Then it returns False
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        network((200, {"status": "starting"}))

        assert client.is_available() is False


class TestResolveUrl:
    """
    Feature: Port file parsing and URL caching

    As the oracle client internals
    I want a stable base URL resolved once from disk
    So that repeated calls avoid redundant file reads
    """

    @pytest.mark.unit
    def test_caches_url_after_first_read(self, tmp_path: Path):
        """
        Scenario: URL is cached after first successful resolve
        Given a port file exists
        When _resolve_url is called twice
        Then the port file is read only once
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        url1 = client._resolve_url()
        url2 = client._resolve_url()

        assert url1 == "http://127.0.0.1:18080"
        assert url1 == url2

    @pytest.mark.unit
    def test_returns_none_for_non_integer_port(self, tmp_path: Path):
        """
        Scenario: Port file contains non-numeric content
        Given a port file with invalid content
        When _resolve_url is called
        Then it returns None
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("not-a-port")
        client = OracleClient(port_file=port_file)

        assert client._resolve_url() is None


class TestInfer:
    """
    Feature: Inference delegation

    As a plugin using the oracle client
    I want to send features and receive a float score
    So that I can use model predictions in my workflow
    """

    @pytest.mark.unit
    def test_returns_float_score_on_success(self, tmp_path: Path, network):
        """
        Scenario: Daemon returns a valid score
        Given a running daemon with a port file
        When infer is called with model name and features
        Then it returns the float score from the response
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        net = network((200, {"score": 0.92}))
        result = client.infer("relevance", {"token_count": 512.0, "depth": 3.0})

        assert isinstance(result, float)
        assert abs(result - 0.92) < 1e-9
        (sent,) = net.requests
        assert sent["method"] == "POST"
        assert sent["path"] == "/infer"
        assert sent["headers"] == {"Content-Type": "application/json"}
        assert json.loads(sent["body"]) == {
            "model": "relevance",
            "features": {"token_count": 512.0, "depth": 3.0},
        }
        assert net.closed == 1

    @pytest.mark.unit
    def test_returns_none_when_daemon_unavailable(self, tmp_path: Path):
        """
        Scenario: Port file is missing
        Given no port file on disk
        When infer is called
        Then it returns None
        """
        client = OracleClient(port_file=tmp_path / "missing.port")
        result = client.infer("relevance", {"x": 1.0})
        assert result is None

    @pytest.mark.unit
    def test_returns_none_on_timeout(self, tmp_path: Path, network):
        """
        Scenario: Daemon does not respond within the timeout
        Given a port file exists but the request times out
        When infer is called with a very small timeout
        Then it returns None
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file, timeout=0.001)

        net = network(TimeoutError("timed out"))
        result = client.infer("relevance", {"x": 1.0})

        assert result is None
        assert net.requests[0]["timeout"] == 0.001
        assert net.closed == 1

    @pytest.mark.unit
    def test_returns_none_when_response_has_no_score(self, tmp_path: Path, network):
        """
        Scenario: Daemon returns a response without a score field
        Given a port file exists and /infer returns an unexpected payload
        When infer is called
        Then it returns None
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        network((200, {"error": "model not loaded"}))
        result = client.infer("relevance", {"x": 1.0})

        assert result is None

    @pytest.mark.unit
    def test_returns_false_on_network_error_during_health(
        self, tmp_path: Path, network
    ):
        """
        Scenario: Daemon connection refused on health check
        Given a port file exists but the daemon is not listening
        When is_available is called
        Then it returns False
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        network(ConnectionRefusedError("connection refused"))

        assert client.is_available() is False

    @pytest.mark.unit
    def test_resets_cached_url_on_network_error(self, tmp_path: Path, network):
        """
        Scenario: Network error clears URL cache so next call re-reads port file
        Given a port file exists and the first call is refused
        When infer is called twice (first fails, second succeeds)
        Then the second call re-reads the port file and succeeds
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)

        call_count = {"n": 0}

        def side_effect(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return ConnectionRefusedError("connection refused")
            return (200, {"score": 0.5})

        network(side_effect)
        first = client.infer("m", {"x": 1.0})
        # The reset is what this test is named for, and the two calls
        # below cannot see it: with the cache left intact the second
        # call still succeeds through the same mock, so deleting
        # ``self._base_url = None`` left this test green.
        assert client._base_url is None, (
            "the failing call did not clear the cached base URL, so the "
            "next call reuses a URL that has already failed instead of "
            "re-reading the port file"
        )
        second = client.infer("m", {"x": 1.0})

        assert first is None
        assert second == 0.5


class TestStatusHandling:
    """
    Feature: Non-2xx replies from the daemon

    As a plugin using the oracle client
    I want error and redirect statuses classified consistently
    So that a bad request is not mistaken for an outage, and vice versa
    """

    @pytest.mark.unit
    @pytest.mark.parametrize("status", [301, 404, 500, 503])
    def test_health_non_2xx_reports_unavailable_and_resets_cache(
        self, tmp_path: Path, network, status: int
    ):
        """
        Scenario: /health answers with a redirect or error status
        Given a port file exists and /health returns a non-2xx status
        When is_available is called
        Then it returns False and clears the cached base URL
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)
        network((status, {"status": "ok"}))

        assert client.is_available() is False
        assert client._base_url is None

    @pytest.mark.unit
    @pytest.mark.parametrize("status", [302, 400, 404, 500])
    def test_infer_non_2xx_returns_none_and_keeps_cache(
        self, tmp_path: Path, network, status: int
    ):
        """
        Scenario: /infer answers with a redirect or error status
        Given a port file exists and /infer returns a non-2xx status
        When infer is called
        Then it returns None and keeps the cached base URL, since the
        daemon answered
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)
        net = network((status, {"score": 0.9}))

        assert client.infer("m", {"x": 1.0}) is None
        assert client._base_url == "http://127.0.0.1:18080"
        assert net.closed == 1

    @pytest.mark.unit
    def test_malformed_reply_is_treated_as_offline(self, tmp_path: Path, network):
        """
        Scenario: The daemon sends a reply http.client cannot parse
        Given a port file exists and the reply has a bad status line
        When infer is called
        Then it returns None and clears the cached base URL
        """
        port_file = tmp_path / "oracle.port"
        port_file.write_text("18080")
        client = OracleClient(port_file=port_file)
        network(client_module.http.client.BadStatusLine("garbage"))

        assert client.infer("m", {"x": 1.0}) is None
        assert client._base_url is None
