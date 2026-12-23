"""A model file is checked once, when the daemon loads it.

Without the check, ``weights: [1, 2]`` or a weight YAML reads as a string
(``1.0e308`` without a signed exponent) raised TypeError inside the request
handler, and the client saw the connection drop with no HTTP response.
``intercept: abc`` came back as a 400 that blamed the client.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from oracle.daemon import _ModelRegistry

_VALID = "weights:\n  a: 1.0\nintercept: 0.5\n"


def _registry(tmp_path: Path, body: str) -> _ModelRegistry:
    (tmp_path / "m.yaml").write_text(body)
    return _ModelRegistry(tmp_path)


def test_a_valid_model_loads(tmp_path: Path) -> None:
    assert _registry(tmp_path, _VALID).list_models() == ["m"]


@pytest.mark.parametrize(
    "body",
    [
        "weights: [1, 2]\n",
        "weights:\n  a: 1.0e308\n",  # YAML reads this as the string "1.0e308"
        "weights:\n  a: true\n",
        "weights:\n  a: .inf\n",
        "weights:\n  a: 1.0\nintercept: abc\n",
        "weights:\n  a: 1.0\nblend: [1]\n",
        "weights:\n  a: 1.0\nblend:\n  ml_weight: high\n",
        "weights:\n  a: 1.0\nsigmoid: maybe\n",
    ],
)
def test_a_malformed_model_fails_the_load_and_names_the_file(
    tmp_path: Path, body: str
) -> None:
    with pytest.raises(ValueError, match="m.yaml"):
        _registry(tmp_path, body)


def test_a_score_that_overflows_is_rejected(tmp_path: Path) -> None:
    """json.dumps would emit the invalid-JSON token Infinity."""
    registry = _registry(tmp_path, "weights:\n  a: 1.0e+300\n")
    with pytest.raises(ValueError, match="finite"):
        registry.infer("m", {"a": 1.0e300})
