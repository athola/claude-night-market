"""Shared line cache for rust-review analysis mixins.

Every analysis mixin walks the file content line by line. Splitting the
content on each dimension would re-scan the whole file repeatedly, so the
split result is cached against the content it came from: the host reads
the same string once per file and passes it to every dimension, so an
identity check is enough to know the cache is still valid.

Defining ``_get_lines`` here also gives each analysis mixin a typed base.
Without it, a mixin's ``self._get_lines(...)`` call refers to a method
that exists only on the composed :class:`RustReviewSkill`, which mypy
cannot see when it checks the mixin in isolation. Inheriting this base
makes the method real on every mixin's own type.

Most dimensions are also the same loop: skip excluded lines, then test a
few regexes and emit a fixed record for each hit. ``_scan_lines`` is that
loop, so a detector only declares its rules.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Sequence

    from ..rust_review_data import Finding

__all__ = ["LineCacheMixin", "LineRule", "described_finding"]

#: (pattern, finding type, recommendation, clippy lint)
LineRule = tuple[re.Pattern[str], str, str, str]


def described_finding(line: int, kind: str, description: str) -> dict[str, Any]:
    """Build the ``{line, type, description}`` record most detectors emit."""
    return {"line": line, "type": kind, "description": description}


class LineCacheMixin:
    """Splits file content into lines once and reuses the result."""

    # Both default to None (immutable) rather than a shared class-level list:
    # a mutable default would be shared across every instance and subclass,
    # so an in-place mutation would silently leak lines between files. The
    # None sentinel makes per-instance isolation structural rather than
    # conventional.
    _cached_content: str | None = None
    _cached_lines: list[str] | None = None

    def _get_lines(self, content: str) -> list[str]:
        """Return ``content.splitlines()``, cached by content identity."""
        lines = self._cached_lines
        if self._cached_content is not content or lines is None:
            lines = content.splitlines()
            self._cached_content = content
            self._cached_lines = lines
        return lines

    def _scan_lines(
        self,
        content: str,
        exclusions: Sequence[re.Pattern[str]],
        groups: Sequence[Sequence[LineRule]],
    ) -> list[Finding]:
        """Report the first matching rule of each group on every line.

        A line matching any exclusion is skipped. Groups are independent,
        so one line can yield a finding per group, in group order.
        """
        issues: list[Finding] = []
        for number, line in enumerate(self._get_lines(content), 1):
            if any(rx.search(line) for rx in exclusions):
                continue
            for group in groups:
                for pattern, kind, recommendation, lint in group:
                    if pattern.search(line):
                        issues.append(
                            {
                                "line": number,
                                "type": kind,
                                "recommendation": recommendation,
                                "clippy_lint": lint,
                            }
                        )
                        break
        return issues
