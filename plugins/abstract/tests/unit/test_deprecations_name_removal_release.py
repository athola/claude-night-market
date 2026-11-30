"""Each deprecated abstract shim names the release that removes it.

A warning that said "will be removed" could never be seen to be overdue.
Removal is one release after the 1.10 line: 1.11.0.
"""

from __future__ import annotations

from collections.abc import Callable

import pytest

from abstract.config import SkillValidationConfig
from abstract.tokens import estimate_tokens
from abstract.utils import (
    extract_frontmatter,
    parse_frontmatter_fields,
    parse_yaml_frontmatter,
    validate_skill_frontmatter,
)

SKILL = "---\nname: x\ndescription: y\n---\n\nBody."

SHIMS: dict[str, Callable[[], object]] = {
    "estimate_tokens": lambda: estimate_tokens("hello world"),
    "extract_frontmatter": lambda: extract_frontmatter(SKILL),
    "parse_frontmatter_fields": lambda: parse_frontmatter_fields("name: x"),
    "validate_skill_frontmatter": lambda: validate_skill_frontmatter(
        SKILL, SkillValidationConfig()
    ),
    "parse_yaml_frontmatter": lambda: parse_yaml_frontmatter(SKILL),
}


@pytest.mark.unit
@pytest.mark.parametrize("name", sorted(SHIMS))
def test_deprecated_shim_warning_names_the_removal_release(name: str) -> None:
    """GIVEN a deprecated shim
    WHEN it is called
    THEN its DeprecationWarning names the shim and the release removing it
    """
    with pytest.warns(DeprecationWarning, match=rf"^{name} .*removed in 1\.11\.0"):
        SHIMS[name]()
