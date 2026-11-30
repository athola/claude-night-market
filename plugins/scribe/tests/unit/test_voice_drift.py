"""The voice-drift report flags a revision that moved the writer's markers.

A rewrite pulls text toward one polished register: fewer contractions,
function words and first-person pronouns (arXiv 2604.22142). This report
compares a draft with its revision on those markers and on mean sentence
length. It is a report, never a gate: it always exits 0, and a flag asks
for a human look rather than another rewrite. The cutoffs (30% and 5
occurrences, 150-word floor) are uncalibrated and recorded as such.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scribe.voice_drift import MIN_WORDS, compare

SRC = Path(__file__).resolve().parents[2] / "src"

# 160 words in a contracted, first-person register.
CASUAL = (
    "I don't think we can ship this yet. It's close, but I've seen it "
    "fail twice and we haven't found why. My guess is the cache. "
) * 6
# The same content in the register a polishing pass produces.
POLISHED = (
    "Shipping this release is premature at present. The release is close; "
    "however, it has failed twice, and the cause remains unidentified. "
    "The cache is the likely cause. "
) * 6


def _flagged(draft: str, revised: str) -> set[str]:
    return {flag.marker for flag in compare(draft, revised).flags}


class TestWhatIsFlagged:
    """Feature: a marker that moved far enough is flagged."""

    def test_a_polishing_pass_flags_contractions_and_pronouns(self) -> None:
        """GIVEN a casual first-person draft
        WHEN the revision drops its contractions and pronouns
        THEN both markers are flagged
        """
        assert {"contractions", "first_person"} <= _flagged(CASUAL, POLISHED)

    def test_a_marker_from_zero_is_flagged_without_dividing_by_zero(self) -> None:
        """GIVEN a draft with no contractions
        WHEN the revision adds many
        THEN contractions are flagged and nothing raises
        """
        assert "contractions" in _flagged(POLISHED, CASUAL)

    def test_sentence_length_moving_is_flagged(self) -> None:
        """GIVEN a draft of short sentences
        WHEN the revision joins them into long ones
        THEN mean sentence length is flagged
        """
        short = "The test ran. It failed. We looked. The cache was stale. " * 20
        long = (
            "The test ran and it failed, so we looked at the logs and found "
            "that the cache was stale. "
        ) * 10
        assert "sentence_length" in _flagged(short, long)


def test_function_word_rate_falling_is_flagged() -> None:
    """GIVEN a draft dense with function words
    WHEN the revision strips them into telegraphic prose
    THEN the function-word rate is flagged
    """
    dense = "The cat and the dog sat on the mat in the sun at the end of the day. " * 10
    sparse = (
        "Cat, dog sat, mat warm, sun high, day ending. Pets rested near porch steps. "
        * 12
    )
    assert "function_word_rate" in _flagged(dense, sparse)


class TestWhatIsNotFlagged:
    """Feature: small or tiny changes stay quiet."""

    def test_an_identical_revision_flags_nothing(self) -> None:
        """GIVEN a revision identical to the draft
        WHEN they are compared
        THEN no marker is flagged
        """
        assert _flagged(CASUAL, CASUAL) == set()

    def test_a_large_relative_move_under_5_occurrences_is_quiet(self) -> None:
        """GIVEN a draft with two contractions
        WHEN the revision removes both (100% but 2 occurrences)
        THEN contractions are not flagged
        """
        body = "The build ran on the server and the tests passed again. " * 15
        draft = "It's done. Don't wait. " + body
        revised = "It is done. Do not wait. " + body
        assert "contractions" not in _flagged(draft, revised)

    def test_text_under_the_word_floor_is_not_judged(self) -> None:
        """GIVEN a draft shorter than the word floor
        WHEN it is compared with a polished revision
        THEN nothing is flagged and the report says it was too short
        """
        short = " ".join(CASUAL.split()[: MIN_WORDS - 10])
        report = compare(short, POLISHED)
        assert report.flags == []
        assert report.too_short

    def test_code_is_not_counted_as_voice(self) -> None:
        """GIVEN a revision that only removes a code block full of I and don't
        WHEN they are compared
        THEN no marker is flagged
        """
        code = "\n\n```text\n" + "I don't we're I'm my we " * 20 + "\n```\n"
        assert _flagged(POLISHED + code, POLISHED) == set()


class TestCommandLine:
    """Feature: the report runs between two files and never fails."""

    def _run(
        self, tmp_path: Path, draft: str, revised: str
    ) -> subprocess.CompletedProcess[str]:
        before, after = tmp_path / "draft.md", tmp_path / "revised.md"
        before.write_text(draft, encoding="utf-8")
        after.write_text(revised, encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-m", "scribe.voice_drift", str(before), str(after)],
            capture_output=True,
            text=True,
            env={"PYTHONPATH": str(SRC)},
            check=False,
        )

    @pytest.mark.parametrize(
        ("draft", "revised"),
        [(CASUAL, POLISHED), (CASUAL, CASUAL), ("Too short.", "Short.")],
        ids=["drift", "none", "too-short"],
    )
    def test_it_always_exits_0(self, tmp_path: Path, draft: str, revised: str) -> None:
        """GIVEN any pair of files
        WHEN the report runs
        THEN it exits 0
        """
        run = self._run(tmp_path, draft, revised)
        assert run.returncode == 0, run.stderr

    def test_a_flag_is_printed_with_both_values(self, tmp_path: Path) -> None:
        """GIVEN a polishing revision
        WHEN the report runs
        THEN it names the marker with its before and after values
        """
        run = self._run(tmp_path, CASUAL, POLISHED)
        assert "drift: contractions" in run.stdout
        assert "look" in run.stdout.lower()

    def test_a_short_text_is_reported_as_not_judged(self, tmp_path: Path) -> None:
        """GIVEN a text under the word floor
        WHEN the report runs
        THEN it says the pair was not judged and prints no drift line
        """
        run = self._run(tmp_path, "Too short.", "Short.")
        assert f"not judged: a text is under {MIN_WORDS} words" in run.stdout
        assert "drift:" not in run.stdout
