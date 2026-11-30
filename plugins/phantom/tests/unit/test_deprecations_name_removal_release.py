"""Each deprecated phantom name says which release removes it.

"In the next minor release" could never be seen to be overdue. Removal is
one release after the 1.10 line: 1.11.0.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from phantom import loop
from phantom.cost import estimate_screenshot_tokens
from phantom.stuck import ScreenshotTracker, StuckPolicy

DEPRECATED: dict[str, Callable[[], object]] = {
    "estimate_screenshot_tokens": lambda: estimate_screenshot_tokens(10, 10),
    "phantom.loop.ClientSetup": lambda: loop.ClientSetup,
    "ScreenshotTracker.hash_history": lambda: ScreenshotTracker().hash_history,
    "StuckPolicy.recovery_action": lambda: StuckPolicy().recovery_action,
}


@pytest.mark.parametrize("name", sorted(DEPRECATED))
def test_deprecation_warning_names_the_removal_release(name: str) -> None:
    """GIVEN a deprecated phantom name
    WHEN it is used
    THEN its DeprecationWarning names it and the release that removes it
    """
    with pytest.warns(DeprecationWarning, match=r"removed in 1\.11\.0") as record:
        DEPRECATED[name]()
    assert any(name in str(warning.message) for warning in record)
