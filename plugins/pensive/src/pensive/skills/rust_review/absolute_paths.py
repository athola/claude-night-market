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
# A char literal such as '"', so its quote opens no string. A lifetime
# ('a) has no closing quote and is left alone.
_CHAR_RE = re.compile(r"'(?:\\.|[^'\\])'")
# Raw strings, with or without hashes and a b prefix: they hold no
# escapes, and the closing quote must carry as many hashes as the opener.
_RAW_STRING_RE = re.compile(r'\bb?r(#*)".*?"\1')
# The quote that ends a string continued from an earlier line: one not
# escaped by an odd run of backslashes.
_STRING_END_RE = re.compile(r'(?<!\\)(?:\\\\)*"')
_COMMENT_END_RE = re.compile(r"\*/")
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
        in_string = False
        macro_depth = 0
        # A macro_rules! line whose brace opens on a later line.
        macro_pending = False
        for number, source_line in enumerate(lines, start=1):
            raw = source_line
            # Resume after a comment or string opened on an earlier line.
            if in_string or in_block_comment:
                rest = _after_open_literal(raw, in_string)
                if rest is None:
                    continue
                raw = rest
                in_string = in_block_comment = False
            stripped = raw.strip()
            if macro_depth:
                macro_depth += raw.count("{") - raw.count("}")
                continue
            if macro_pending or stripped.startswith("macro_rules!"):
                macro_pending = "{" not in raw
                macro_depth = max(raw.count("{") - raw.count("}"), 0)
                continue
            if in_use or _USE_RE.match(stripped):
                in_use = ";" not in stripped
                continue
            # No `*` here: a block comment's continuation lines are skipped
            # above while it is open, and a `*` outside one is a dereference.
            if stripped.startswith(("//", "#[", "#![")):
                continue
            code, in_block_comment, in_string = _code_outside_literals(raw)
            issues.extend(_absolute_path_findings(number, code))
        return {"absolute_paths_issues": issues}


def _code_outside_literals(raw: str) -> tuple[str, bool, bool]:
    """Blank string, char and comment text out of one line of Rust.

    Returns the remaining code, then whether a block comment and whether
    a string literal opened on this line runs onto the next one.
    """
    in_block_comment = in_string = False
    # Placeholders hold no quote, so a quote left after this opens
    # a string that runs onto the next line.
    code = _RAW_STRING_RE.sub("0", raw)
    code = _STRING_RE.sub("0", _CHAR_RE.sub("0", code))
    code = _BLOCK_COMMENT_RE.sub(" ", code)
    code = code.split("//", 1)[0]
    if "/*" in code:
        code, in_block_comment = code.split("/*", 1)[0], True
    if '"' in code:
        # A quote left after whole strings are removed opens one
        # that runs onto the next line.
        code, in_string = code.split('"', 1)[0], True
    return code, in_block_comment, in_string


def _after_open_literal(raw: str, in_string: bool) -> str | None:
    """Return the text after the string or block comment closing on this line.

    ``in_string`` picks which one is open. None means it stays open past
    this line.
    """
    closer = _STRING_END_RE if in_string else _COMMENT_END_RE
    end = closer.search(raw)
    return None if end is None else raw[end.end() :]


def _absolute_path_findings(number: int, code: str) -> list[Finding]:
    """Return one finding per crate-rooted path in a line of literal-free code."""
    return [
        {
            "line": number,
            "type": "absolute_path",
            "recommendation": f"`{match.group(0)}`: {ABSOLUTE_PATH_REC}",
            "clippy_lint": "clippy::absolute_paths",
        }
        for match in ABSOLUTE_PATH_RE.finditer(code)
    ]
