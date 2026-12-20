"""Regression test for the December 2026 math review of leyline cost bounds."""

from __future__ import annotations

from leyline.usage_logger import price_bounds


def test_glm_flash_is_not_priced_as_glm() -> None:
    """AB-M4: the glm-5.3 prefix row bounded glm-5.3-flash above its own price.

    Flash lists 0.15 in and 0.50 out with no cached rate, so its true floor
    is unknown and it stays unpriced, as session_cost.py leaves it.
    """
    assert price_bounds("glm-5.3-flash") is None
    assert price_bounds("glm-5.3") == (0.26, 4.40)
