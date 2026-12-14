"""Scorer protocol and YAML-backed implementation."""

from __future__ import annotations

import http.client
import json as _json
import logging
import math
from http import HTTPStatus
from pathlib import Path as _Path
from typing import Protocol
from urllib.parse import urlsplit

# Issue #518: PyYAML is declared in pyproject.toml but the gauntlet
# precommit hook runs under the system Python, which may not have it.
# Guard the import so YamlScorer reports unavailable() instead of
# crashing the hook on every `git commit`.
try:
    import yaml as _yaml

    _HAS_YAML = True
except ImportError:  # pragma: no cover - exercised only on hosts without PyYAML
    _yaml = None  # type: ignore[assignment]  # sentinel; guarded by _HAS_YAML at call sites
    _HAS_YAML = False

_log = logging.getLogger(__name__)

_DAEMON_HOST = "127.0.0.1"


class Scorer(Protocol):
    """Inference backend contract.

    Phase 1: YamlScorer (pure Python dot product).
    Phase 2: SidecarScorer (HTTP to localhost daemon).
    """

    def score(self, features: dict[str, float]) -> float | None:
        """Return a score for the feature vector, or None when there is none."""
        ...  # pragma: no cover

    def available(self) -> bool:
        """Return True if the scorer is ready for inference."""
        ...  # pragma: no cover

    @property
    def blend_weights(self) -> tuple[float, float]:
        """Return (word_overlap_weight, ml_weight) blend weights."""
        ...  # pragma: no cover


class YamlScorer:
    """Pure-Python logistic regression from exported YAML coefficients.

    Computes: sigmoid(dot(weights, features) + intercept)
    Zero external dependencies beyond pyyaml.
    """

    def __init__(self, model_path: str) -> None:
        """Load model coefficients from the given YAML path."""
        self._weights: dict[str, float] = {}
        self._intercept: float = 0.0
        self._use_sigmoid: bool = True
        self._blend: tuple[float, float] = (0.5, 0.5)
        self._loaded: bool = False
        self._load(model_path)

    def _load(self, model_path: str) -> None:
        """Load model coefficients from YAML."""
        if not _HAS_YAML or _yaml is None:
            # PyYAML unavailable: stay unloaded so available() returns False
            # and score() returns None (issue #518). The None check also
            # narrows _yaml for the type checker without an assert, which
            # python -O would strip.
            self._loaded = False
            return
        try:
            with open(model_path) as f:
                data = _yaml.safe_load(f)
            if not isinstance(data, dict):
                return
            self._weights = {
                str(k): float(v) for k, v in data.get("weights", {}).items()
            }
            self._intercept = float(data.get("intercept", 0.0))
            self._use_sigmoid = bool(data.get("sigmoid", True))
            blend = data.get("blend", {})
            wo = max(0.0, float(blend.get("word_overlap_weight", 0.5)))
            ml = max(0.0, float(blend.get("ml_weight", 0.5)))
            total = wo + ml
            if total > 0:
                wo, ml = wo / total, ml / total
            else:
                wo, ml = 0.5, 0.5
            self._blend = (wo, ml)
            self._loaded = bool(self._weights)
        except (OSError, _yaml.YAMLError, ValueError, TypeError) as exc:
            _log.warning("Failed to load model from %s: %s", model_path, exc)
            self._loaded = False

    def score(self, features: dict[str, float]) -> float | None:
        """Compute dot product of weights and features, plus intercept.

        None when no model loaded: 0.0 is a real score and would be blended.
        """
        if not self._loaded:
            return None
        linear = sum(w * features.get(name, 0.0) for name, w in self._weights.items())
        linear += self._intercept
        if self._use_sigmoid:
            # Numerically stable sigmoid: avoids OverflowError from
            # math.exp() when |linear| > ~709.
            if linear >= 0:
                return 1.0 / (1.0 + math.exp(-linear))
            z = math.exp(linear)
            return z / (1.0 + z)
        return linear

    def available(self) -> bool:
        """Return True if model loaded successfully."""
        return self._loaded

    @property
    def blend_weights(self) -> tuple[float, float]:
        """Return (word_overlap_weight, ml_weight) tuple."""
        return self._blend


class SidecarScorer:
    """Delegates inference to the oracle daemon over HTTP.

    NOTE: This class intentionally duplicates HTTP logic found in
    ``oracle.client.OracleClient``.  Per ADR-0001 (Plugin Dependency
    Isolation), gauntlet must not import from oracle.  If a third
    plugin needs the same client, extract it into leyline.
    """

    def __init__(  # noqa: D107 - params documented in class docstring
        self,
        port_file: _Path,
        model: str = "quality_v1",
        timeout: float = 2.0,
    ) -> None:
        self._port_file = port_file
        self._model = model
        self._timeout = timeout
        self._base_url: str | None = None
        self._blend: tuple[float, float] | None = None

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

    def _request(
        self,
        base: str,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, bytes]:
        """Send one request to the daemon and return (status, body).

        http.client fixes the scheme to plain HTTP on the loopback host,
        so no file: or custom scheme can reach this call. It does not
        raise on a 4xx/5xx status and does not follow redirects: callers
        check the status themselves.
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

    def available(self) -> bool:
        """Check if the oracle daemon is running."""
        base = self._resolve_url()
        if base is None:
            return False
        try:
            status, raw = self._request(base, "GET", "/health")
            if status >= HTTPStatus.MULTIPLE_CHOICES:
                # A 4xx/5xx (and a redirect, which is not followed) means
                # no usable daemon at this address, as urlopen's HTTPError
                # did before.
                self._base_url = None
                return False
            data = _json.loads(raw)
            return bool(data.get("status") == "ok")
        except (OSError, http.client.HTTPException, _json.JSONDecodeError):
            self._base_url = None
            return False

    def score(self, features: dict[str, float]) -> float | None:
        """Send features to daemon and return score, or None without one.

        None, not 0.0, for an unreachable daemon or an answer with no
        score: 0.0 is a real score and would be blended into the ranking.
        Also caches blend weights from the response so ``blend_weights``
        reflects the model's configuration.
        """
        base = self._resolve_url()
        if base is None:
            return None
        try:
            body = _json.dumps(
                {
                    "model": self._model,
                    "features": features,
                }
            ).encode()
            status, raw = self._request(
                base,
                "POST",
                "/infer",
                body=body,
                headers={"Content-Type": "application/json"},
            )
            if status >= HTTPStatus.MULTIPLE_CHOICES:
                # The daemon answered; a 400/404 is a bad request, not an
                # outage, so the cached address stays.
                return None
            data = _json.loads(raw)
            blend = data.get("blend", {})
            if blend:
                self._blend = (
                    float(blend.get("word_overlap_weight", 0.5)),
                    float(blend.get("ml_weight", 0.5)),
                )
            if "score" not in data:
                return None
            return float(data["score"])
        except (OSError, http.client.HTTPException, ValueError):
            # ValueError covers json.JSONDecodeError and a non-numeric score.
            self._base_url = None
            return None

    @property
    def blend_weights(self) -> tuple[float, float]:
        """Return blend weights from the daemon's model config.

        Falls back to (0.5, 0.5) until the first successful
        ``score()`` call populates the cache.
        """
        if self._blend is not None:
            return self._blend
        return (0.5, 0.5)
