"""Regression tests for defects found in the 2026-10 bug review."""

from __future__ import annotations

import http.client
import io
import json
import threading
from pathlib import Path

import pytest
from daemon_lifecycle import _read_payload

from oracle.daemon import InferenceDaemon

MODEL = "weights:\n  a: 1.0\nintercept: 0.0\nsigmoid: true\n"


@pytest.mark.unit
@pytest.mark.parametrize("payload", ["null", "[]", '"Stop"', "3"])
def test_read_payload_survives_non_object_payload(monkeypatch, payload: str) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(payload))

    assert _read_payload().get("hook_event_name", "") == ""


@pytest.mark.unit
def test_read_payload_survives_undecodable_stdin(monkeypatch) -> None:
    stdin = io.TextIOWrapper(io.BytesIO(b"\xff\xfe\x00"), encoding="utf-8")
    monkeypatch.setattr("sys.stdin", stdin)

    assert _read_payload().get("hook_event_name", "") == ""


def _post_raw(port: int, data: bytes) -> tuple[int, bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(
            "POST", "/infer", body=data, headers={"Content-Type": "application/json"}
        )
        reply = conn.getresponse()
        return reply.status, reply.read()
    finally:
        conn.close()


def _post(port: int, body: dict) -> tuple[int, dict]:
    status, raw = _post_raw(port, json.dumps(body).encode())
    return status, json.loads(raw)


@pytest.fixture
def daemon(tmp_path: Path):
    (tmp_path / "m.yaml").write_text(MODEL)
    server = InferenceDaemon(models_dir=tmp_path)
    thread = threading.Thread(target=server._server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()


@pytest.mark.unit
@pytest.mark.parametrize("model", [["m"], {"m": 1}, 7])
def test_infer_answers_400_for_non_string_model(daemon, model) -> None:
    status, _ = _post(daemon.port, {"model": model, "features": {"a": 1}})

    assert status == 400


@pytest.mark.unit
def test_infer_rejects_non_finite_feature(daemon) -> None:
    status, _ = _post_raw(daemon.port, b'{"model": "m", "features": {"a": NaN}}')

    assert status == 400


@pytest.mark.unit
def test_infer_answers_400_for_an_integer_too_large_for_a_float(daemon) -> None:
    """float() raises OverflowError on a huge JSON integer; that is bad input."""
    body = b'{"model": "m", "features": {"a": 1' + b"0" * 400 + b"}}"
    status, _ = _post_raw(daemon.port, body)

    assert status == 400
