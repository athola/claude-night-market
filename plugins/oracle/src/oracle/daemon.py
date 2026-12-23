"""HTTP inference daemon for oracle plugin.

Serves ML model inference over HTTP on localhost using stdlib http.server.
Loads YAML model files from a directory and serves /health and /infer
endpoints.
"""

from __future__ import annotations

import argparse
import json
import math
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import yaml


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _validate_model(path: Path, data: dict[str, Any]) -> None:
    """Check the fields ``infer`` trusts, once, at the load boundary.

    A malformed model is a server-side defect. Found here it stops the
    daemon from starting with a message naming the file. Found mid-request
    it raised TypeError in the handler and dropped the connection.
    """
    weights = data.get("weights", {})
    if not isinstance(weights, dict) or not all(
        isinstance(k, str) and _is_number(v) for k, v in weights.items()
    ):
        raise ValueError(
            f"model file {path}: weights must map feature names to finite numbers"
        )
    if not _is_number(data.get("intercept", 0.0)):
        raise ValueError(f"model file {path}: intercept must be a finite number")
    blend = data.get("blend", {})
    if not isinstance(blend, dict) or not all(_is_number(v) for v in blend.values()):
        raise ValueError(f"model file {path}: blend weights must be finite numbers")
    if not isinstance(data.get("sigmoid", False), bool):
        raise ValueError(f"model file {path}: sigmoid must be true or false")


class _ModelRegistry:
    """Load .yaml model files from a directory and run inference."""

    def __init__(self, models_dir: Path) -> None:
        self._models: dict[str, dict[str, Any]] = {}
        self._load(models_dir)

    def _load(self, models_dir: Path) -> None:
        if not models_dir.is_dir():
            raise ValueError(f"models directory not found: {models_dir}")
        for path in sorted(models_dir.glob("*.yaml")):
            name = path.stem
            with path.open() as fh:
                data = yaml.safe_load(fh)
            if not isinstance(data, dict):
                raise ValueError(f"model file {path} is empty or not a mapping")
            _validate_model(path, data)
            self._models[name] = data

    def list_models(self) -> list[str]:
        """Return sorted list of loaded model names."""
        return sorted(self._models.keys())

    def infer(self, model_name: str, features: dict[str, float]) -> dict[str, Any]:
        """Run inference and return score with metadata.

        Returns a dict with ``score`` (float) and ``blend``
        (word_overlap/ml weight pair parsed from the model YAML).

        Raises KeyError if model_name is unknown, and ValueError if
        ``features`` is not a mapping of the model's feature names to
        numbers.

        The missing-feature check exists because ``features.get(feat, 0.0)``
        cannot tell a feature whose value is genuinely zero from one whose
        name was misspelled. Without it a typo returned HTTP 200 and a
        well-formed score computed on a zero-filled vector, while a missing
        ``model`` field got a 400. This is a network boundary. A caller
        cannot see the difference from the outside.
        """
        model = self._models[model_name]
        weights: dict[str, float] = model.get("weights", {})
        intercept: float = float(model.get("intercept", 0.0))

        if not isinstance(features, dict):
            raise ValueError("'features' must be a JSON object")

        missing = sorted(name for name in weights if name not in features)
        if missing:
            raise ValueError(f"Missing feature(s): {', '.join(missing)}")

        linear = intercept
        for feat, w in weights.items():
            try:
                value = float(features[feat])
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    f"Feature {feat!r} is not a number: {features[feat]!r}"
                ) from exc
            if not math.isfinite(value):
                raise ValueError(f"Feature {feat!r} is not finite: {value!r}")
            linear += w * value

        if model.get("sigmoid", False):
            clamped = max(-500.0, min(500.0, linear))
            score = 1.0 / (1.0 + math.exp(-clamped))
        else:
            score = linear
        if not math.isfinite(score):
            raise ValueError("the features produce a score that is not finite")

        blend_cfg = model.get("blend", {})
        wo = max(0.0, float(blend_cfg.get("word_overlap_weight", 0.5)))
        ml = max(0.0, float(blend_cfg.get("ml_weight", 0.5)))
        total = wo + ml
        if total > 0:
            wo, ml = wo / total, ml / total
        else:
            wo, ml = 0.5, 0.5

        return {"score": score, "blend": {"word_overlap_weight": wo, "ml_weight": ml}}


class _InferenceServer(HTTPServer):
    """HTTPServer subclass that carries a model registry reference."""

    def __init__(
        self,
        server_address: tuple[str, int],
        registry: _ModelRegistry,
    ) -> None:
        """Initialise server with a pre-built registry."""
        self.registry = registry
        super().__init__(server_address, _InferenceHandler)


#: The largest request body /infer accepts. A feature vector is a few KB.
MAX_REQUEST_BYTES = 1024 * 1024


class _InferenceHandler(BaseHTTPRequestHandler):
    """Handle GET /health and POST /infer."""

    server: _InferenceServer  # type narrowing for mypy
    # HTTPServer serves one connection at a time: without a socket timeout,
    # a client that declares a body and sends none blocks every later request.
    timeout = 5

    def log_message(  # noqa: A002 - overrides stdlib BaseHTTPRequestHandler.log_message signature
        self,
        format: str,
        *args: Any,  # noqa: A002 - overrides stdlib BaseHTTPRequestHandler.log_message signature
    ) -> None:
        """Suppress default access log output."""

    def _send_json(self, status: int, body: Any) -> None:
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler requires uppercase verb methods
        """Dispatch GET requests."""
        if self.path == "/health":
            self._send_json(
                200,
                {"status": "ok", "models": self.server.registry.list_models()},
            )
        else:
            self._send_json(404, {"error": f"Not found: {self.path}"})

    def _read_json_object(self) -> dict[str, Any] | None:
        """Parse the request body as a JSON object, or send a 400 and return None."""
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = -1
        # read(-1) blocks until the client closes, and this server answers
        # one request at a time, so a negative length stalled /health too.
        if not 0 <= length <= MAX_REQUEST_BYTES:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return None
        raw = self.rfile.read(length) if length else b""

        if not raw:
            self._send_json(400, {"error": "Empty request body"})
            return None

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return None

        if not isinstance(payload, dict):
            self._send_json(400, {"error": "Request body must be a JSON object"})
            return None
        return payload

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler requires uppercase verb methods
        """Dispatch POST requests."""
        if self.path != "/infer":
            self._send_json(404, {"error": f"Not found: {self.path}"})
            return

        payload = self._read_json_object()
        if payload is None:
            return

        model_name: str | None = payload.get("model")
        features = payload.get("features", {})

        if not model_name:
            self._send_json(400, {"error": "Missing 'model' field"})
            return
        if not isinstance(model_name, str):
            self._send_json(400, {"error": "'model' must be a string"})
            return

        try:
            result = self.server.registry.infer(model_name, features)
        except KeyError:
            self._send_json(404, {"error": f"Unknown model: {model_name!r}"})
            return
        except ValueError as exc:
            self._send_json(400, {"error": str(exc)})
            return

        self._send_json(200, result)


class InferenceDaemon:
    """Manage lifecycle of the inference HTTP server.

    Parameters
    ----------
    host:
        Bind address (default ``127.0.0.1``).
    port:
        TCP port. Pass ``0`` to let the OS pick a free port.
    models_dir:
        Directory containing ``*.yaml`` model files.
    port_file:
        Path where the bound port number is written after startup.

    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 0,
        models_dir: Path | None = None,
        port_file: Path | None = None,
    ) -> None:
        """Initialise and bind the server socket."""
        self._models_dir = models_dir or Path("models")
        self._port_file: Path | None = port_file
        self._registry = _ModelRegistry(self._models_dir)
        self._server = _InferenceServer((host, port), self._registry)

    @property
    def port(self) -> int:
        """Actual bound port (resolved after the socket is open)."""
        return self._server.server_address[1]

    @property
    def port_file(self) -> Path | None:
        """Path to the port file (may be None if not configured)."""
        return self._port_file

    def serve_forever(self) -> None:
        """Write port file then start serving requests (blocks)."""
        if self._port_file is not None:
            self._port_file.write_text(str(self.port))
        self._server.serve_forever()

    def shutdown(self) -> None:
        """Stop the server loop and release the listening socket."""
        self._server.shutdown()
        self._server.server_close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Oracle HTTP inference daemon")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--models-dir", type=Path, default=Path("models"))
    parser.add_argument("--port-file", type=Path, default=None)
    return parser.parse_args()


if __name__ == "__main__":  # pragma: no cover
    args = _parse_args()
    d = InferenceDaemon(
        host=args.host,
        port=args.port,
        models_dir=args.models_dir,
        port_file=args.port_file,
    )
    try:
        d.serve_forever()
    except KeyboardInterrupt:
        d.shutdown()
