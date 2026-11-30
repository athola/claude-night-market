"""The deprecated group_by_theme alias names the release that removes it.

Removal is one release after the 1.10 line: 1.11.0.
"""

from __future__ import annotations

import pytest

from tome.synthesis import ranker


@pytest.mark.unit
def test_group_by_theme_warning_names_the_removal_release() -> None:
    """GIVEN the deprecated alias
    WHEN it is called
    THEN its DeprecationWarning names the release that removes it
    """
    with pytest.warns(DeprecationWarning, match=r"removed in 1\.11\.0"):
        ranker.group_by_theme([])
