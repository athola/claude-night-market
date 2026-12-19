#!/usr/bin/env python3
"""PreToolUse hook: block slop markers in prose posted to GitHub.

Markdown in this repository is scanned for slop before merge
(`.claude/rules/slop-scan-for-docs.md`). Prose a session posts straight to
an issue, a pull request or a Discussion never passes that gate, and the
workflows that post it (`minister:create-issue`, `attune:war-room`,
`abstract:insight-engine`, `/sanctum:pr-review`, `/sanctum:fix-pr`) all
go through one command line: `gh`. This hook reads that command, isolates
the body, and blocks the call when the body carries a marker.

Bodies are found in `--body`, `--body-file`, `gh api -f body=...`,
`gh api -F body=@file`, `gh api --input file.json`, and any variable of
a `gh api graphql` call. Code spans and
fenced blocks are removed before scanning, because a shell command quoted
in a comment legitimately holds `--` and `->`.

Exit 2 with a reason on stderr is the documented PreToolUse block. A
command the hook cannot parse is allowed through: the guard covers the
common path and must not wedge a post it cannot read. A bug in the hook
itself raises, which Claude Code reports as a non-blocking error, so it
also cannot wedge a post.

Stdlib only. A project hook runs under whatever `python3` is on PATH, so
it cannot import scribe or pyyaml (LL-011).
"""

from __future__ import annotations

import json
import re
import shlex
import sys
from collections.abc import Iterator
from pathlib import Path

# A `gh` call that writes prose. Read-only forms (view, list, `gh api` GET
# with no body) fall through: a body is required before anything is scanned.
_POSTING_RE = re.compile(
    r"""\bgh\s+
        (?:
            (?:issue|pr)\s+(?:create|comment|edit|review|close)\b
          | discussion\s+(?:create|comment|edit)\b
          | release\s+(?:create|edit)\b
          | api\b
        )
    """,
    re.VERBOSE,
)

# Characters that never belong in a gh command outside the prose body, so
# they are safe to match against the whole command when no body is found.
_UNAMBIGUOUS = {
    "em dash": re.compile("—"),
    "smart quote": re.compile("[“”‘’]"),
    "unicode arrow": re.compile("→"),
}

_TIER1_WORDS = (
    "comprehensive",
    "seamless",
    "seamlessly",
    "actionable",
    "robust",
    "leverage",
    "delve",
    "myriad",
    "streamline",
    "empower",
    "cutting-edge",
)

# Applied to an isolated body with code removed, where prose context keeps
# false positives low.
_BODY_MARKERS = {
    **_UNAMBIGUOUS,
    "ASCII arrow in prose": re.compile(r"\w\s->\s\w"),
    "double dash in prose": re.compile(r"\w\s--\s\w"),
    "'+' as a conjunction": re.compile(r"[A-Za-z]\s\+\s[A-Za-z]"),
    "tier-1 slop word": re.compile(
        r"\b(?:" + "|".join(_TIER1_WORDS) + r")\b", re.IGNORECASE
    ),
}

# Indentation is allowed, so a fence nested under a list item is code too.
_FENCE_RE = re.compile(r"^[ \t]*(```|~~~).*?^[ \t]*\1[^\n]*$", re.MULTILINE | re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")

_INLINE_BODY_FLAGS = {"--body", "-b", "--notes", "--comment", "-c"}
_FILE_BODY_FLAGS = {"--body-file", "--notes-file"}
_API_FIELD_FLAGS = {"-f", "-F", "--field", "--raw-field"}
_BODY_KEYS = {"body", "body[text]"}


def is_posting_command(command: str) -> bool:
    """True when the command can write prose to a GitHub channel."""
    return bool(_POSTING_RE.search(command))


def strip_code(text: str) -> str:
    """Remove fenced blocks and inline code spans from markdown."""
    return _INLINE_CODE_RE.sub(" ", _FENCE_RE.sub(" ", text))


def _read(path_str: str, root: Path) -> str | None:
    if path_str == "-":
        return None  # stdin: not readable before the command runs
    path = Path(path_str)
    if not path.is_absolute():
        path = root / path
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def _json_bodies(value: object) -> Iterator[str]:
    """Yield every string stored under a body key, at any depth.

    A review payload carries the summary in `body` and each line comment
    in `comments[].body`, so a top-level lookup would miss most of it.
    """
    if isinstance(value, dict):
        for key, item in value.items():
            if key in _BODY_KEYS and isinstance(item, str):
                yield item
            else:
                yield from _json_bodies(item)
    elif isinstance(value, list):
        for item in value:
            yield from _json_bodies(item)


def extract_body(command: str, root: Path) -> str | None:
    """Return the post body, or None when it cannot be isolated."""
    try:
        tokens = shlex.split(command)
    except ValueError:
        return None  # unbalanced quotes or a heredoc

    # A GraphQL mutation names its body variable freely (`-f b=...`), so
    # every field but the query itself is treated as prose.
    graphql = "graphql" in tokens
    # -F is a typed field for `gh api` and --body-file for issue and pr.
    api = any(t == "gh" and n == "api" for t, n in zip(tokens, tokens[1:]))
    parts: list[str] = []
    # Plain zip: hooks run under the system python3, which may be 3.9,
    # and a crash there exits 1, which never blocks.
    for tok, nxt in zip(tokens, [*tokens[1:], None]):
        if tok.startswith(("--body=", "--notes=", "--comment=")):
            parts.append(tok.split("=", 1)[1])
        elif nxt is None:
            continue
        elif tok in _INLINE_BODY_FLAGS:
            parts.append(nxt)
        elif tok in _FILE_BODY_FLAGS or (tok == "-F" and not api):
            text = _read(nxt, root)
            if text is not None:
                parts.append(text)
        elif tok in _API_FIELD_FLAGS:
            key, _, val = nxt.partition("=")
            is_body = key != "query" if graphql else key in _BODY_KEYS
            if not is_body or not val:
                continue
            if tok == "-F" and val.startswith("@"):
                text = _read(val[1:], root)
                if text is not None:
                    parts.append(text)
            else:
                parts.append(val)
        elif tok == "--input":
            text = _read(nxt, root)
            if text is None:
                continue
            try:
                parts.extend(_json_bodies(json.loads(text)))
            except json.JSONDecodeError:
                continue
    return "\n".join(parts) if parts else None


def scan_command(command: str, root: Path | None = None) -> list[str]:
    """Return the names of slop markers in a posting command's body.

    An isolated body gets the full marker set, with code removed. Without
    one, only the unambiguous characters are matched, against the whole
    command. A command that posts nothing is never scanned.
    """
    if not is_posting_command(command):
        return []
    body = extract_body(command, root or Path.cwd())
    if body is not None:
        prose = strip_code(body)
        return [name for name, pat in _BODY_MARKERS.items() if pat.search(prose)]
    return [name for name, pat in _UNAMBIGUOUS.items() if pat.search(command)]


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if not isinstance(payload, dict) or payload.get("tool_name") != "Bash":
        return 0
    tool_input = payload.get("tool_input")
    command = tool_input.get("command") if isinstance(tool_input, dict) else None
    if not isinstance(command, str) or not command:
        return 0

    cwd = payload.get("cwd")
    findings = scan_command(command, Path(cwd) if isinstance(cwd, str) else None)
    if not findings:
        return 0

    sys.stderr.write(
        "Blocked: the post body carries slop markers "
        f"({', '.join(findings)}).\n"
        "Rewrite the body and retry. Replace em dashes and arrows with words "
        "or punctuation, straighten smart quotes, and cut the tier-1 words. "
        "Code inside backticks is not scanned. The rules are in "
        ".claude/rules/slop-scan-for-docs.md.\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
