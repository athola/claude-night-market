"""``scribe.preservation.main`` runs in-process so its lines are measured.

The subprocess tests in ``test_preservation.py`` check the same behavior
through a child interpreter, which coverage does not follow.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scribe.preservation import main


def _write_pair(tmp_path: Path, draft: str, revised: str) -> list[str]:
    before, after = tmp_path / "draft.md", tmp_path / "revised.md"
    before.write_text(draft, encoding="utf-8")
    after.write_text(revised, encoding="utf-8")
    return [str(before), str(after)]


class TestMainOutput:
    """Feature: the command lists lost and added facts and sets the exit code."""

    def test_a_lost_number_is_printed_as_missing_and_exits_1(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a revision that dropped 48
        WHEN main runs
        THEN it prints the fact as missing, counts it, and returns 1
        """
        status = main(_write_pair(tmp_path, "It cut 48% of it.", "It cut much."))

        assert status == 1
        assert capsys.readouterr().out.splitlines() == [
            "missing: 48",
            "1 missing, 0 added",
        ]

    def test_an_added_fact_is_printed_but_does_not_fail(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a revision that only added a number
        WHEN main runs
        THEN it prints the addition and returns 0
        """
        status = main(_write_pair(tmp_path, "It cut some.", "It cut 12 of them."))

        assert status == 0
        assert capsys.readouterr().out.splitlines() == [
            "added: 12",
            "0 missing, 1 added",
        ]

    def test_a_faithful_revision_prints_only_the_summary(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a revision that kept every fact
        WHEN main runs
        THEN only the zero-count summary is printed and it returns 0
        """
        status = main(_write_pair(tmp_path, "It cut 48% of it.", "It cut 48% of it!"))

        assert status == 0
        assert capsys.readouterr().out == "0 missing, 0 added\n"

    def test_allow_flag_excuses_a_deliberate_removal(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a dropped fact named by --allow
        WHEN main runs
        THEN it is not reported missing and the exit code is 0
        """
        args = _write_pair(tmp_path, "It cut 48% of it.", "It cut much.")

        status = main([*args, "--allow", "48"])

        assert status == 0
        assert capsys.readouterr().out == "0 missing, 0 added\n"

    def test_allow_flag_excuses_only_the_fact_it_names(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN two dropped facts and one --allow
        WHEN main runs
        THEN the unexcused fact is still reported and the exit code is 1
        """
        args = _write_pair(tmp_path, "It cut 48% and 12% of it.", "It cut much.")

        status = main([*args, "--allow", "48"])

        assert status == 1
        assert capsys.readouterr().out.splitlines() == [
            "missing: 12",
            "1 missing, 0 added",
        ]

    def test_repeated_allow_flags_each_excuse_a_fact(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN two dropped facts and two --allow flags
        WHEN main runs
        THEN neither is reported missing
        """
        args = _write_pair(tmp_path, "It cut 48% and 12% of it.", "It cut much.")

        status = main([*args, "--allow", "48", "--allow", "12"])

        assert status == 0
        assert capsys.readouterr().out == "0 missing, 0 added\n"
