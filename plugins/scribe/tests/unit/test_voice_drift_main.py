"""``scribe.voice_drift.main`` runs in-process so its lines are measured.

The subprocess tests in ``test_voice_drift.py`` check the same behavior
through a child interpreter, which coverage does not follow.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scribe.voice_drift import MIN_WORDS, main

CASUAL = (
    "I don't think we can ship this yet. It's close, but I've seen it "
    "fail twice and we haven't found why. My guess is the cache. "
) * 6
POLISHED = (
    "Shipping this release is premature at present. The release is close; "
    "however, it has failed twice, and the cause remains unidentified. "
    "The cache is the likely cause. "
) * 6


def _write_pair(tmp_path: Path, draft: str, revised: str) -> list[str]:
    before, after = tmp_path / "draft.md", tmp_path / "revised.md"
    before.write_text(draft, encoding="utf-8")
    after.write_text(revised, encoding="utf-8")
    return [str(before), str(after)]


class TestMainOutput:
    """Feature: the command prints what moved and always returns 0."""

    def test_a_drifting_revision_prints_each_flag_and_a_summary(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a polishing revision
        WHEN main runs
        THEN each moved marker is printed with its values and the count follows
        """
        status = main(_write_pair(tmp_path, CASUAL, POLISHED))

        lines = capsys.readouterr().out.splitlines()
        assert status == 0
        assert lines[:-1] == [
            "drift: contractions from 24 to 0",
            "drift: first_person from 30 to 0",
            "drift: function_word_rate from 0.231 to 0.407",
        ]
        assert lines[-1].startswith("3 markers moved.")

    def test_an_unchanged_revision_reports_zero_markers_moved(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN identical texts
        WHEN main runs
        THEN no drift line is printed and the summary says 0 markers moved
        """
        status = main(_write_pair(tmp_path, CASUAL, CASUAL))

        out = capsys.readouterr().out
        assert status == 0
        assert "drift:" not in out
        assert out.startswith("0 markers moved.")

    def test_a_short_text_is_not_judged_and_names_the_floor(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a text under the word floor
        WHEN main runs
        THEN it prints the not-judged line, with no summary, and returns 0
        """
        status = main(_write_pair(tmp_path, "Too short.", CASUAL))

        assert status == 0
        assert capsys.readouterr().out == (
            f"not judged: a text is under {MIN_WORDS} words\n"
        )

    def test_a_missing_file_is_an_argument_error_not_a_zero_exit(
        self, tmp_path: Path
    ) -> None:
        """GIVEN a path that does not exist
        WHEN main runs
        THEN the read error propagates instead of reporting a clean result
        """
        with pytest.raises(FileNotFoundError):
            main([str(tmp_path / "absent.md"), str(tmp_path / "also-absent.md")])

    def test_missing_arguments_exit_with_usage_error(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN no file arguments
        WHEN main runs
        THEN argparse exits with status 2 and names the missing arguments
        """
        with pytest.raises(SystemExit) as exit_info:
            main([])

        assert exit_info.value.code == 2
        assert "draft" in capsys.readouterr().err
