#!/usr/bin/env python3
"""Nen Court validator: Markdown line wrapping at 80 characters (issue #406).

Graduates the "Markdown line wrapping at 80 chars" constraint from the
Soft Vow layer (skill instructions in CLAUDE.md / .claude/rules/) to the
Nen Court layer (external validator agent).

Contract (per imbue:vow-enforcement skill):

    input  (stdin JSON):
      {"text": "...", "filename": "x.md"}    # single doc
      {"files": ["a.md", "b.md"]}            # list of files

    output (stdout JSON):
      {
        "verdict": "pass" | "violation" | "inconclusive",
        "evidence": [{"file": "...", "line": N, "length": L, "preview": "..."}],
        "recommendation": "..."
      }

    exit code:
      0 = pass         (phase advances)
      1 = violation    (phase blocked until fixed or user overrides)
      2 = inconclusive (flag for human review, do not block)

The validator skips lines that cannot reasonably wrap: code blocks,
tables, headings, frontmatter, link/image references, and lines
dominated by URLs or inline code spans.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any


def _validator_root() -> Path:
    """Workspace root that bounds caller-supplied validator paths.

    Honors ``IMBUE_VALIDATOR_ROOT`` so CI can pin the root explicitly.
    Otherwise it falls back to the current working directory.
    """
    override = os.environ.get("IMBUE_VALIDATOR_ROOT")
    if override:
        return Path(override).resolve()
    return Path.cwd().resolve()


def _is_path_safe(path: str, root: Path | None = None) -> bool:
    """Return True if *path* resolves inside the validator root.

    Defends against caller-supplied paths in the validator payload that
    escape the workspace via ``..`` or absolute paths to system files.
    Symlinks are resolved before the prefix check.
    """
    base = (root or _validator_root()).resolve()
    try:
        candidate = Path(path).resolve()
    except (OSError, RuntimeError):
        return False
    try:
        candidate.relative_to(base)
    except ValueError:
        return False
    return True


DEFAULT_MAX_WIDTH = 80
_PREVIEW_MAX = 90  # Truncate evidence preview at 90 chars (just past 80-char rule).

# A backtick fence's info string may not hold a backtick.
_FENCE_PATTERN = re.compile(r"^\s*(`{3,}(?!.*`)|~{3,})")
_TABLE_PATTERN = re.compile(r"^\s*\|")
_HEADING_PATTERN = re.compile(r"^\s*#{1,6}\s")
_LINK_REF_PATTERN = re.compile(r"^\s*\[[^\]]+\]:\s+\S+")
_FRONTMATTER_FENCE = re.compile(r"^---\s*$")
_URL_PATTERN = re.compile(r"https?://\S+")
_INLINE_CODE_PATTERN = re.compile(r"`[^`]+`")


_LINE_KIND_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (_FENCE_PATTERN, "code-fence"),
    (_FRONTMATTER_FENCE, "frontmatter-fence"),
    (_HEADING_PATTERN, "heading"),
    (_TABLE_PATTERN, "table"),
    (_LINK_REF_PATTERN, "link-ref"),
)


def classify_line(line: str, *, in_code_block: bool) -> str:
    """Classify a markdown line.

    Returns one of: 'blank', 'code-fence', 'code', 'heading', 'table',
    'link-ref', 'frontmatter-fence', 'prose'.
    """
    if in_code_block:
        return "code"
    stripped = line.rstrip()
    if stripped == "":
        return "blank"
    for pattern, kind in _LINE_KIND_RULES:
        if pattern.match(stripped):
            return kind
    return "prose"


def _strip_unwrappable_tokens(line: str) -> str:
    """Remove URLs and inline code spans before measuring length.

    Both are unbreakable: a line whose excess length comes from a
    long URL or a long backtick-quoted token is not a wrap violation.
    """
    no_urls = _URL_PATTERN.sub("", line)
    no_inline_code = _INLINE_CODE_PATTERN.sub("", no_urls)
    return no_inline_code


def exceeds_budget(line: str, *, max_width: int = DEFAULT_MAX_WIDTH) -> bool:
    """Return True iff *line* breaks the wrap budget after stripping URLs/code."""
    if len(line) <= max_width:
        return False
    measured = _strip_unwrappable_tokens(line)
    return len(measured) > max_width


def _closes_fence(line: str, fence: str) -> bool:
    """Return True iff *line* closes the fence opened by *fence*.

    CommonMark closes a fence only on the same character, at least as
    long, with nothing after it, so an inner marker of another kind or a
    shorter length is code.
    """
    stripped = line.strip()
    marker = stripped[: len(stripped) - len(stripped.lstrip(fence[0]))]
    return len(marker) >= len(fence) and stripped == marker


def validate_text(
    text: str,
    *,
    filename: str = "<text>",
    max_width: int = DEFAULT_MAX_WIDTH,
) -> dict[str, Any]:
    """Validate a single markdown document.

    Returns a verdict dict with verdict, evidence list, and recommendation.
    """
    fence = ""
    in_frontmatter = False
    evidence: list[dict[str, Any]] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        # Track frontmatter state: doc starting with --- on line 1 sets in_frontmatter.
        if lineno == 1 and _FRONTMATTER_FENCE.match(raw):
            in_frontmatter = True
            continue
        if in_frontmatter:
            if _FRONTMATTER_FENCE.match(raw):
                in_frontmatter = False
            continue

        if fence:
            if _closes_fence(raw, fence):
                fence = ""
            continue
        opening = _FENCE_PATTERN.match(raw)
        if opening:
            fence = opening.group(1)
            continue
        kind = classify_line(raw, in_code_block=False)
        if kind != "prose":
            continue
        if exceeds_budget(raw, max_width=max_width):
            evidence.append(
                {
                    "file": filename,
                    "line": lineno,
                    "length": len(raw),
                    "preview": raw[:_PREVIEW_MAX]
                    + ("..." if len(raw) > _PREVIEW_MAX else ""),
                }
            )

    if evidence:
        return {
            "verdict": "violation",
            "evidence": evidence,
            "recommendation": (
                "Wrap prose lines at 80 characters. Break at sentence "
                "boundaries first, then at clause/word boundaries. "
                "See .claude/rules/markdown-formatting.md."
            ),
        }
    return {"verdict": "pass", "evidence": [], "recommendation": ""}


def validate_files(
    paths: list[str],
    *,
    max_width: int = DEFAULT_MAX_WIDTH,
    enforce_root: bool = False,
    root: Path | None = None,
) -> dict[str, Any]:
    """Validate a list of markdown files on disk.

    Aggregates verdicts: pass if all pass, violation if any violates,
    inconclusive if any file is missing or unreadable.

    When ``enforce_root`` is True, paths are rejected if they resolve
    outside *root* (or the validator root from IMBUE_VALIDATOR_ROOT /
    cwd). Library callers default to the permissive mode. The stdin
    driver (``main``) opts in to enforcement to defend against
    caller-supplied paths in JSON payloads.
    """
    all_evidence: list[dict[str, Any]] = []
    inconclusive = False
    for path in paths:
        if enforce_root and not _is_path_safe(path, root=root):
            # Caller-supplied path escapes the workspace root. Treat as
            # inconclusive (do not block, do not silently pass) so the
            # operator can investigate. CI sets IMBUE_VALIDATOR_ROOT to
            # the repo root if cwd is not appropriate.
            inconclusive = True
            all_evidence.append(
                {
                    "file": path,
                    "error": "path outside workspace root (rejected)",
                    "line": 0,
                    "length": 0,
                }
            )
            continue
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except FileNotFoundError:
            inconclusive = True
            all_evidence.append(
                {"file": path, "error": "not found", "line": 0, "length": 0}
            )
            continue
        except OSError as exc:
            inconclusive = True
            all_evidence.append(
                {"file": path, "error": f"unreadable: {exc}", "line": 0, "length": 0}
            )
            continue
        result = validate_text(text, filename=path, max_width=max_width)
        all_evidence.extend(result["evidence"])

    real_violations = [ev for ev in all_evidence if "error" not in ev]
    if real_violations:
        return {
            "verdict": "violation",
            "evidence": all_evidence,
            "recommendation": (
                "Wrap prose lines at 80 characters. Break at sentence "
                "boundaries first, then at clause/word boundaries. "
                "See .claude/rules/markdown-formatting.md."
            ),
        }
    if inconclusive:
        return {
            "verdict": "inconclusive",
            "evidence": all_evidence,
            "recommendation": (
                "Some files were not found or could not be read; "
                "validator cannot determine compliance."
            ),
        }
    return {"verdict": "pass", "evidence": [], "recommendation": ""}


def main() -> None:
    """Entry point for stdin-driven validator invocation."""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError as exc:
        print(
            json.dumps(
                {
                    "verdict": "inconclusive",
                    "evidence": [{"error": f"invalid JSON on stdin: {exc}"}],
                    "recommendation": "Send a JSON object with 'text' or 'files'.",
                }
            )
        )
        sys.exit(2)

    max_width = int(payload.get("max_width", DEFAULT_MAX_WIDTH))

    if "files" in payload:
        # Stdin-driven path: enforce workspace root to defend against
        # caller-supplied paths escaping cwd.
        result = validate_files(
            list(payload["files"]), max_width=max_width, enforce_root=True
        )
    elif "text" in payload:
        result = validate_text(
            str(payload["text"]),
            filename=str(payload.get("filename", "<text>")),
            max_width=max_width,
        )
    else:
        result = {
            "verdict": "inconclusive",
            "evidence": [{"error": "missing 'text' or 'files' key"}],
            "recommendation": "Send a JSON object with 'text' or 'files'.",
        }

    print(json.dumps(result))
    if result["verdict"] == "pass":
        sys.exit(0)
    if result["verdict"] == "violation":
        sys.exit(1)
    sys.exit(2)


if __name__ == "__main__":
    main()
