"""Absolute-path analysis for Rust review.

Flags items reached through a crate-rooted path of three or more
segments outside `use` declarations, the shape clippy::absolute_paths
lints. See modules/absolute-paths.md.
"""

from __future__ import annotations

import re
from typing import Any

from ..rust_review_data import ABSOLUTE_PATH_RE, ABSOLUTE_PATH_REC, Finding
from .line_cache import LineCacheMixin

__all__ = ["AbsolutePathsMixin"]

_STRING_RE = re.compile(r'"(?:\\.|[^"\\])*"')
_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/")
_USE_RE = re.compile(r"^(?:pub(?:\([^)]*\))?\s+)?use\b")


class AbsolutePathsMixin(LineCacheMixin):
    """Mixin flagging absolute paths that belong in a `use` declaration."""

    def analyze_absolute_paths(
        self,
        context: Any,
        file_path: str,
    ) -> dict[str, Any]:
        """Report each crate-rooted path of three or more segments.

        Skipped, as clippy skips them or as they are not code: `use`
        declarations (to their closing `;`), attributes and derives,
        comments, string literals, macro calls, and `macro_rules!`
        bodies, where an absolute path is what makes the macro work at
        any call site.
        """
        lines = self._get_lines(context.get_file_content(file_path))
        issues: list[Finding] = []
        in_use = False
        in_block_comment = False
        macro_depth = 0
        for number, raw in enumerate(lines, start=1):
            if in_block_comment:
                in_block_comment = "*/" not in raw
                continue
            stripped = raw.strip()
            if macro_depth:
                macro_depth += raw.count("{") - raw.count("}")
                continue
            if stripped.startswith("macro_rules!"):
                macro_depth = max(raw.count("{") - raw.count("}"), 0)
                continue
            if in_use or _USE_RE.match(stripped):
                in_use = ";" not in stripped
                continue
            if stripped.startswith("/*"):
                in_block_comment = "*/" not in stripped[2:]
                continue
            if stripped.startswith(("//", "*", "#[", "#![")):
                continue
            code = _BLOCK_COMMENT_RE.sub(" ", _STRING_RE.sub('""', raw))
            code = code.split("//", 1)[0]
            if "/*" in code:
                code, in_block_comment = code.split("/*", 1)[0], True
            for match in ABSOLUTE_PATH_RE.finditer(code):
                issues.append(
                    {
                        "line": number,
                        "type": "absolute_path",
                        "recommendation": f"`{match.group(0)}`: {ABSOLUTE_PATH_REC}",
                        "clippy_lint": "clippy::absolute_paths",
                    }
                )
        return {"absolute_paths_issues": issues}
