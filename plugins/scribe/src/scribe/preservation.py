"""Find the facts a revision pass dropped from a draft.

ADR-0032 rewrites only the spans a slop audit flags, holding numbers,
code, links and sources as drafted. This compares the two versions on
those tokens: fenced and inline code, URLs, arXiv ids, file paths,
version strings and numbers. It reports what the draft had and the
revision lost, and what the revision added.

Matching is on tokens, so a reworded sentence that keeps every fact
passes, and so does one that flips a verb around them. It checks
preservation, not meaning.

Run: ``python -m scribe.preservation DRAFT REVISED [--allow TOKEN]``.
Exits 1 when anything went missing.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from scribe.markdown_spans import FENCED_CODE, INLINE_CODE, URL

__all__ = ["Comparison", "compare", "main"]

# Zero-width and soft characters a cleanup may remove without changing
# anything a reader sees.
_INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u2060\ufeff]")
_ARXIV = re.compile(r"\barxiv\s*:?\s*(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
_PATH = re.compile(r"(?<![\w/.])(?:\.{1,2}/)?(?:[\w-]+/)+[\w.-]*\w\.\w+")
_VERSION = re.compile(r"\b\d+(?:\.\d+){2,}\b")
# A comma joins digits only as a thousands separator: 1,000 is one number,
# 1,2,3 is three.
_NUMBER = re.compile(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
_FENCE_MARK = re.compile(r"^ {0,3}(?:`{3,}|~{3,})[ \t]*$")
_URL_TAIL = ".,;:)]>\"'"


@dataclass
class Comparison:
    """Facts the revision lost and facts it added, as the draft spells them."""

    missing: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)


def _squash(text: str) -> str:
    return " ".join(_INVISIBLE.sub("", text).split())


def _fence(block: str) -> tuple[str, str]:
    """Key a fenced block by its lines and their indent relative to the block.

    Space inside a line is squashed, so `make   test` matches `make test`.
    Indentation is kept, because it is code in Python and YAML, but only
    relative to the block, so a fence moved out of a list still matches.
    """
    lines = block.strip("\n").split("\n")
    lang = lines[0].strip().strip("`~").strip()
    body_lines = lines[1:]
    if body_lines and _FENCE_MARK.match(body_lines[-1]):
        body_lines = body_lines[:-1]
    # A tab counts as four columns, the width a tab-to-space cleanup uses.
    body_lines = [
        _INVISIBLE.sub("", line).rstrip().expandtabs(4) for line in body_lines
    ]
    margin = min(
        (len(line) - len(line.lstrip()) for line in body_lines if line), default=0
    )
    keyed = "\n".join(
        " " * (len(line) - len(line.lstrip()) - margin) + _squash(line)
        for line in body_lines
        if line
    )
    body = _squash(" ".join(body_lines))
    shown = f"```{lang} {body}```" if lang else f"```{body}```"
    return f"fence:{lang}:{keyed}", shown


def _tokens(text: str) -> dict[str, list[str]]:
    """Map each fact's comparison key to how it was written, once per use."""
    found: dict[str, list[str]] = {}
    text = text.replace("\r\n", "\n")

    def take(pattern: re.Pattern[str], make) -> None:
        nonlocal text
        for match in list(pattern.finditer(text)):
            key, shown = make(match)
            found.setdefault(key, []).append(shown)
        text = pattern.sub(lambda m: " " * len(m.group(0)), text)

    take(FENCED_CODE, lambda m: _fence(m.group(0)))
    take(INLINE_CODE, lambda m: (f"code:{_squash(m.group(0).strip('`'))}", m.group(0)))

    def url(m: re.Match[str]) -> tuple[str, str]:
        link = m.group(0).rstrip(_URL_TAIL)
        return f"url:{link}", link

    take(URL, url)
    take(_ARXIV, lambda m: (f"arxiv:{m.group(1)}", f"arXiv {m.group(1)}"))
    take(_PATH, lambda m: (f"path:{m.group(0)}", m.group(0)))
    take(_VERSION, lambda m: (f"version:{m.group(0)}", m.group(0)))

    def number(m: re.Match[str]) -> tuple[str, str]:
        value = m.group(0).replace(",", "").rstrip(".")
        return f"number:{value}", value

    take(_NUMBER, number)
    return found


def _counts(tokens: dict[str, list[str]]) -> Counter[str]:
    return Counter({key: len(spellings) for key, spellings in tokens.items()})


def compare(draft: str, revised: str, allow: tuple[str, ...] = ()) -> Comparison:
    """List the facts ``revised`` lost from ``draft`` and the ones it added.

    ``allow`` names facts removed on purpose, such as a hallucinated path
    a fix deleted. Each is matched the way the draft's own facts are.
    """
    before, after = _tokens(draft), _tokens(revised)
    allowed = {key for item in allow for key in _tokens(item)}
    lost = _counts(before) - _counts(after)
    gained = _counts(after) - _counts(before)
    return Comparison(
        missing=[
            before[key][0] for key in before if key in lost and key not in allowed
        ],
        added=[after[key][0] for key in after if key in gained],
    )


def main(argv: list[str] | None = None) -> int:
    """Compare two files and exit 1 when the revision lost a fact."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("draft", type=Path, help="the version before revision")
    parser.add_argument("revised", type=Path, help="the revised version")
    parser.add_argument(
        "--allow",
        action="append",
        default=[],
        help="a fact removed on purpose; repeat for several",
    )
    args = parser.parse_args(argv)
    result = compare(
        args.draft.read_text(encoding="utf-8"),
        args.revised.read_text(encoding="utf-8"),
        allow=tuple(args.allow),
    )
    for fact in result.missing:
        print(f"missing: {fact}")
    for fact in result.added:
        print(f"added: {fact}")
    print(f"{len(result.missing)} missing, {len(result.added)} added")
    return 1 if result.missing else 0


if __name__ == "__main__":
    sys.exit(main())
