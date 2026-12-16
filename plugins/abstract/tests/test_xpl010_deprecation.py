"""The deprecated estimate_tokens shim is removed, and its replacement exported."""

import pytest

import abstract
import abstract.tokens


def test_estimate_tokens_is_gone_from_the_module_and_the_package():
    """It collided with leyline.tokens.estimate_tokens(files, prompt)."""
    assert not hasattr(abstract.tokens, "estimate_tokens")
    assert "estimate_tokens" not in abstract.__all__
    with pytest.raises(AttributeError):
        _ = abstract.estimate_tokens


def test_the_replacement_is_exported():
    assert "estimate_text_tokens" in abstract.__all__
    assert abstract.estimate_text_tokens("hello world") > 0
