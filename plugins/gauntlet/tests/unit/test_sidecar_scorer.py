"""Tests for SidecarScorer (oracle daemon client)."""

from __future__ import annotations

import http.client
from pathlib import Path

import pytest

from gauntlet.ml.scorer import SidecarScorer
from tests.conftest import fake_daemon


class TestSidecarScorer:
    """
    Feature: Oracle sidecar scorer for gauntlet

    As the gauntlet scoring module
    I want to use the oracle daemon for inference
    So that I can benefit from ONNX Runtime without local deps
    """

    @pytest.mark.unit
    def test_not_available_when_no_port_file(self, tmp_path: Path):
        """
        Scenario: Oracle not installed or not provisioned
        Given no port file exists
        When available() is called
        Then it returns False
        """
        scorer = SidecarScorer(tmp_path / "nonexistent.port")
        assert scorer.available() is False

    @pytest.mark.unit
    def test_score_returns_none_when_unavailable(self, tmp_path: Path):
        """
        Scenario: Oracle unavailable returns 0.0
        Given no oracle daemon running
        When score is called
        Then it returns None
        """
        scorer = SidecarScorer(tmp_path / "nonexistent.port")
        assert scorer.score({"feat_a": 1.0}) is None

    @pytest.mark.unit
    def test_available_when_daemon_healthy(self, tmp_path: Path):
        """
        Scenario: Oracle daemon is running and healthy
        Given a port file and a healthy daemon
        When available() is called
        Then it returns True
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        with fake_daemon(b'{"status": "ok", "models": ["quality_v1"]}') as daemon:
            scorer = SidecarScorer(port_file)
            assert scorer.available() is True

    @pytest.mark.unit
    def test_score_calls_daemon_infer(self, tmp_path: Path):
        """
        Scenario: Score delegates to daemon /infer endpoint
        Given a healthy oracle daemon
        When score is called with features
        Then it returns the daemon's score
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        with fake_daemon(b'{"score": 0.87}') as daemon:
            scorer = SidecarScorer(port_file)
            result = scorer.score({"feat_a": 1.0})
            assert result == pytest.approx(0.87)

    @pytest.mark.unit
    def test_blend_weights_default_before_inference(self, tmp_path: Path):
        """
        Scenario: Blend weights default to 0.5/0.5 before first inference
        Given a sidecar scorer that has not called score() yet
        When blend_weights is accessed
        Then it returns the neutral default (0.5, 0.5)
        """
        scorer = SidecarScorer(tmp_path / "nonexistent.port")
        assert scorer.blend_weights == (0.5, 0.5)

    # ------------------------------------------------------------------
    # _resolve_url cache hit (line 58)
    # ------------------------------------------------------------------

    @pytest.mark.unit
    def test_resolve_url_uses_cached_base_url(self, tmp_path: Path):
        """
        Scenario: Port file is only read once; subsequent calls use the cache
        Given a scorer whose _base_url is already populated
        When available() is called a second time
        Then the daemon is called at the cached URL, not the port file again
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("9000")

        scorer = SidecarScorer(port_file)

        with fake_daemon(b'{"status": "ok"}') as daemon:
            # First call reads the port file and caches the URL.
            assert scorer.available() is True

        # Remove the port file; a second available() must still work via cache.
        port_file.unlink()

        with fake_daemon(b'{"status": "ok"}') as daemon2:
            result = scorer.available()

        assert result is True
        assert len(daemon2.requests) == 1
        assert daemon2.requests[0]["url"] == "http://127.0.0.1:9000/health"

    # ------------------------------------------------------------------
    # _resolve_url non-integer port file (line 71 - ValueError branch)
    # ------------------------------------------------------------------

    @pytest.mark.unit
    def test_not_available_when_port_file_has_non_integer_content(self, tmp_path: Path):
        """
        Scenario: Port file contains garbage text, not a port number
        Given a port file that contains "not-a-port"
        When available() is called
        Then it returns False without raising
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("not-a-port")
        scorer = SidecarScorer(port_file)
        assert scorer.available() is False

    @pytest.mark.unit
    def test_score_returns_none_when_port_file_has_non_integer_content(
        self, tmp_path: Path
    ):
        """
        Scenario: score() returns 0.0 when port file is non-integer
        Given a port file that contains "garbage"
        When score() is called
        Then it returns None
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("garbage")
        scorer = SidecarScorer(port_file)
        assert scorer.score({"feat_a": 1.0}) is None

    # ------------------------------------------------------------------
    # Health check network errors (lines 126, 133-134)
    # ------------------------------------------------------------------

    @pytest.mark.unit
    def test_available_returns_false_on_url_error(self, tmp_path: Path):
        """
        Scenario: Network error during health check
        Given a valid port file but the daemon is unreachable
        When available() is called and the connection is refused
        Then it returns False and resets the cached URL
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        scorer = SidecarScorer(port_file)

        with fake_daemon(raises=ConnectionRefusedError("connection refused")):
            result = scorer.available()

        assert result is False
        assert scorer._base_url is None

    @pytest.mark.unit
    def test_available_returns_false_on_malformed_json(self, tmp_path: Path):
        """
        Scenario: Daemon returns malformed JSON on /health
        Given a valid port file but the health response is not valid JSON
        When available() is called
        Then it returns False and resets the cached URL
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        scorer = SidecarScorer(port_file)

        with fake_daemon(b"not json {{") as daemon:
            result = scorer.available()

        assert result is False
        assert scorer._base_url is None

    @pytest.mark.unit
    def test_available_returns_false_when_status_not_ok(self, tmp_path: Path):
        """
        Scenario: Daemon returns JSON with status != "ok"
        Given a valid port file and a daemon that reports an error status
        When available() is called
        Then it returns False
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        scorer = SidecarScorer(port_file)

        with fake_daemon(b'{"status": "degraded"}') as daemon:
            result = scorer.available()

        assert result is False

    # ------------------------------------------------------------------
    # /infer blend weight caching (lines 146-148)
    # ------------------------------------------------------------------

    @pytest.mark.unit
    def test_score_caches_blend_weights_from_response(self, tmp_path: Path):
        """
        Scenario: Daemon returns blend weights alongside the score
        Given a daemon that returns blend weights in its /infer response
        When score() is called
        Then blend_weights reflects the daemon's configuration
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        payload = (
            b'{"score": 0.75, "blend": {"word_overlap_weight": 0.3, "ml_weight": 0.7}}'
        )

        scorer = SidecarScorer(port_file)

        with fake_daemon(payload) as daemon:
            result = scorer.score({"feat_a": 0.5})

        assert result == pytest.approx(0.75)
        assert scorer.blend_weights == pytest.approx((0.3, 0.7))

    @pytest.mark.unit
    def test_blend_weights_returns_cached_value_after_inference(self, tmp_path: Path):
        """
        Scenario: blend_weights returns the cached tuple after score()
        Given a scorer whose _blend has been populated via score()
        When blend_weights is accessed
        Then it returns the cached value, not the default
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        payload = (
            b'{"score": 0.6, "blend": {"word_overlap_weight": 0.4, "ml_weight": 0.6}}'
        )

        scorer = SidecarScorer(port_file)

        with fake_daemon(payload) as daemon:
            scorer.score({"feat_a": 0.5})

        # Now access blend_weights without patching: must use the cache (line 192).
        assert scorer.blend_weights == pytest.approx((0.4, 0.6))

    # ------------------------------------------------------------------
    # /infer network errors (lines 175, 180-182)
    # ------------------------------------------------------------------

    @pytest.mark.unit
    def test_score_returns_none_on_url_error_during_infer(self, tmp_path: Path):
        """
        Scenario: Network error during /infer call
        Given a valid port file but the /infer request times out
        When score() is called
        Then it returns None and resets the cached URL
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        scorer = SidecarScorer(port_file)

        with fake_daemon(raises=TimeoutError("timed out")):
            result = scorer.score({"feat_a": 1.0})

        assert result is None
        assert scorer._base_url is None

    @pytest.mark.unit
    def test_score_returns_none_on_malformed_json_from_infer(self, tmp_path: Path):
        """
        Scenario: Daemon returns malformed JSON on /infer
        Given a valid port file and a daemon that returns bad JSON
        When score() is called
        Then it returns None and resets the cached URL
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        scorer = SidecarScorer(port_file)

        with fake_daemon(b"{{bad json}}") as daemon:
            result = scorer.score({"feat_a": 1.0})

        assert result is None
        assert scorer._base_url is None

    @pytest.mark.unit
    def test_score_returns_none_on_value_error_from_infer(self, tmp_path: Path):
        """
        Scenario: Daemon returns JSON with a non-numeric score field
        Given a valid port file and a daemon that returns {"score": "NaN"}
        When score() is called
        Then it returns None and resets the cached URL
        """
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")

        scorer = SidecarScorer(port_file)

        with fake_daemon(b'{"score": "not-a-float"}') as daemon:
            result = scorer.score({"feat_a": 1.0})

        assert result is None
        assert scorer._base_url is None


class TestAnUnusableResponseIsNotAZeroScore:
    """A malformed or refused answer must not blend in as a real 0.0."""

    @pytest.mark.unit
    def test_a_response_without_a_score_is_none(self, tmp_path: Path) -> None:
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        with fake_daemon(b'{"blend": {}}') as daemon:
            assert SidecarScorer(port_file).score({"feat_a": 1.0}) is None

    @pytest.mark.unit
    def test_an_http_error_keeps_the_daemon_address(self, tmp_path: Path) -> None:
        """The daemon answered; a 400 is a bad request, not an outage."""
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        scorer = SidecarScorer(port_file)
        with fake_daemon(b'{"error": "bad"}', status=400):
            assert scorer.score({"feat_a": 1.0}) is None
        assert scorer._base_url is not None


class TestTheDaemonBoundary:
    """Status codes and transport errors that http.client leaves to us."""

    @pytest.mark.unit
    def test_infer_is_a_json_post_to_the_loopback_port(self, tmp_path: Path) -> None:
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        with fake_daemon(b'{"score": 0.5}') as daemon:
            SidecarScorer(port_file, timeout=3.5).score({"feat_a": 1.0})
        (req,) = daemon.requests
        assert req["method"] == "POST"
        assert req["url"] == "http://127.0.0.1:12345/infer"
        assert req["headers"] == {"Content-Type": "application/json"}
        assert req["body"] == b'{"model": "quality_v1", "features": {"feat_a": 1.0}}'
        assert req["timeout"] == 3.5
        assert req["closed"] is True

    @pytest.mark.unit
    def test_health_is_a_get_and_the_connection_is_closed(self, tmp_path: Path) -> None:
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        with fake_daemon(b'{"status": "ok"}') as daemon:
            SidecarScorer(port_file).available()
        (req,) = daemon.requests
        assert req["method"] == "GET"
        assert req["url"] == "http://127.0.0.1:12345/health"
        assert req["closed"] is True

    @pytest.mark.unit
    def test_connection_is_closed_when_the_request_fails(self, tmp_path: Path) -> None:
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        with fake_daemon(raises=ConnectionRefusedError()) as daemon:
            SidecarScorer(port_file).available()
        assert daemon.requests[0]["closed"] is True

    @pytest.mark.unit
    @pytest.mark.parametrize("status", [302, 404, 500, 503])
    def test_health_error_status_is_unavailable_and_drops_the_address(
        self, tmp_path: Path, status: int
    ) -> None:
        """A body saying ok does not count when the status is an error."""
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        scorer = SidecarScorer(port_file)
        with fake_daemon(b'{"status": "ok"}', status=status):
            assert scorer.available() is False
        assert scorer._base_url is None

    @pytest.mark.unit
    @pytest.mark.parametrize("status", [302, 404, 500, 503])
    def test_infer_error_status_is_none_and_keeps_the_address(
        self, tmp_path: Path, status: int
    ) -> None:
        """A body carrying a score does not count when the status is an error."""
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        scorer = SidecarScorer(port_file)
        with fake_daemon(b'{"score": 0.9}', status=status):
            assert scorer.score({"feat_a": 1.0}) is None
        assert scorer._base_url is not None

    @pytest.mark.unit
    def test_a_protocol_error_is_an_outage(self, tmp_path: Path) -> None:
        port_file = tmp_path / "daemon.port"
        port_file.write_text("12345")
        scorer = SidecarScorer(port_file)
        with fake_daemon(raises=http.client.BadStatusLine("garbage")):
            assert scorer.available() is False
        assert scorer._base_url is None
        with fake_daemon(raises=http.client.IncompleteRead(b"")):
            assert scorer.score({"feat_a": 1.0}) is None
        assert scorer._base_url is None
