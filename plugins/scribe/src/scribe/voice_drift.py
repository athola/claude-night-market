"""Report the voice markers a revision pass moved.

Any rewrite pulls text toward a shared polished register: fewer
contractions, function words and first-person pronouns (arXiv
2604.22142). This compares a draft with its revision on those markers
and on mean sentence length, with code and URLs removed first.

It is a report and never a gate. A flag asks a person to look at the
revision, not for another rewrite, which would pull the same way. The
cutoffs are uncalibrated: a marker is flagged when it moved at least 30%
and by at least 5 (occurrences, or words for sentence length), and text
under 150 words is not judged.

Run: ``python -m scribe.voice_drift DRAFT REVISED``. Always exits 0.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from scribe.markdown_spans import FENCED_CODE, INLINE_CODE, URL

__all__ = ["MIN_WORDS", "Flag", "Report", "compare", "main"]

MIN_WORDS = 150
_RELATIVE = 0.30
_ABSOLUTE = 5

_WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*")
_CONTRACTION = re.compile(
    r"\b(?:\w+n['’]t|\w+['’](?:re|ve|ll|m|d)"
    r"|(?:it|that|there|what|he|she|let|here|who)['’]s)\b",
    re.IGNORECASE,
)
_FIRST_PERSON = re.compile(
    r"\b(?:i|me|my|mine|myself|we|us|our|ours|ourselves)\b", re.IGNORECASE
)
_FUNCTION_WORDS = frozenset(
    "a an the and but or so of to in on at by for with from as is are was "
    "were be been it this that these those there here not no if then than "
    "just very really also too all some any much".split()
)
_SENTENCE_END = re.compile(r"[.!?]+(?:\s+|$)")


@dataclass
class Flag:
    """One marker that moved past both cutoffs."""

    marker: str
    before: float
    after: float


@dataclass
class Report:
    """Flagged markers, or ``too_short`` when either text is under the floor."""

    flags: list[Flag] = field(default_factory=list)
    too_short: bool = False


@dataclass
class _Markers:
    words: int
    contractions: int
    first_person: int
    function_words: int
    sentences: int


def _prose(text: str) -> str:
    for pattern in (FENCED_CODE, INLINE_CODE, URL):
        text = pattern.sub(" ", text)
    return text


def _measure(text: str) -> _Markers:
    prose = _prose(text)
    words = _WORD.findall(prose)
    return _Markers(
        words=len(words),
        contractions=len(_CONTRACTION.findall(prose)),
        first_person=len(_FIRST_PERSON.findall(prose)),
        function_words=sum(word.lower() in _FUNCTION_WORDS for word in words),
        sentences=max(1, len([s for s in _SENTENCE_END.split(prose) if s.strip()])),
    )


def _moved(before: float, after: float, absolute: float) -> bool:
    change = abs(after - before)
    if change < absolute:
        return False
    return before == 0 or change / before >= _RELATIVE


def compare(draft: str, revised: str) -> Report:
    """Flag each marker that moved from ``draft`` to ``revised``."""
    old, new = _measure(draft), _measure(revised)
    if min(old.words, new.words) < MIN_WORDS:
        return Report(too_short=True)
    flags = [
        Flag(name, before, after)
        for name, before, after in (
            ("contractions", old.contractions, new.contractions),
            ("first_person", old.first_person, new.first_person),
        )
        if _moved(before, after, _ABSOLUTE)
    ]
    # A rate moves with length, so it is compared as a rate and the
    # 5-occurrence cutoff is applied to the count it implies.
    old_rate = old.function_words / old.words
    new_rate = new.function_words / new.words
    if _moved(old_rate * new.words, new.function_words, _ABSOLUTE):
        flags.append(Flag("function_word_rate", round(old_rate, 3), round(new_rate, 3)))
    old_length, new_length = old.words / old.sentences, new.words / new.sentences
    if _moved(old_length, new_length, _ABSOLUTE):
        flags.append(
            Flag("sentence_length", round(old_length, 1), round(new_length, 1))
        )
    return Report(flags=flags)


def main(argv: list[str] | None = None) -> int:
    """Print the markers that moved. Returns 0 whatever it finds."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("draft", type=Path, help="the version before revision")
    parser.add_argument("revised", type=Path, help="the revised version")
    args = parser.parse_args(argv)
    report = compare(
        args.draft.read_text(encoding="utf-8"),
        args.revised.read_text(encoding="utf-8"),
    )
    if report.too_short:
        print(f"not judged: a text is under {MIN_WORDS} words")
        return 0
    for flag in report.flags:
        print(f"drift: {flag.marker} from {flag.before} to {flag.after}")
    print(
        f"{len(report.flags)} markers moved. A flag asks for a person to look "
        "at the revision, not for another rewrite. Cutoffs are uncalibrated."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
