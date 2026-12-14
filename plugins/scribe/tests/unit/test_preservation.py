"""The preservation check finds facts a revision pass dropped.

ADR-0032 rewrites only the spans an audit flags and holds numbers, code,
links and sources as drafted. Nothing checked that. This compares a draft
with its revision on the tokens a rewrite must not lose. It is named for
what it checks, not "meaning": a flipped verb keeps every token and
passes, which the war-room review raised.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scribe.preservation import compare

SRC = Path(__file__).resolve().parents[2] / "src"


def _missing(draft: str, revised: str, allow: tuple[str, ...] = ()) -> list[str]:
    return compare(draft, revised, allow=allow).missing


class TestWhatCountsAsLost:
    """Feature: a fact present in the draft and absent from the revision."""

    @pytest.mark.parametrize(
        ("draft", "revised", "lost"),
        [
            ("It cut 48% of the content.", "It cut much of the content.", "48"),
            (
                "See https://arxiv.org/abs/2604.13006 for detail.",
                "See https://arxiv.org/abs/2604.13007 for detail.",
                "https://arxiv.org/abs/2604.13006",
            ),
            ("Run `make lint` first.", "Run the linter first.", "`make lint`"),
            (
                "Edit plugins/scribe/data/en.yaml now.",
                "Edit the catalog now.",
                "plugins/scribe/data/en.yaml",
            ),
            (
                "Per arXiv 2601.08070, bans fail.",
                "Per one study, bans fail.",
                "arXiv 2601.08070",
            ),
            ("Bump to 1.10.5 today.", "Bump the version today.", "1.10.5"),
        ],
        ids=["number", "url", "inline-code", "path", "arxiv", "version"],
    )
    def test_a_dropped_fact_is_reported(
        self, draft: str, revised: str, lost: str
    ) -> None:
        """GIVEN a draft holding a fact
        WHEN the revision drops or changes it
        THEN the fact is reported missing
        """
        assert lost in _missing(draft, revised)

    def test_a_dropped_fence_is_reported(self) -> None:
        """GIVEN a draft with a fenced block
        WHEN the revision removes it
        THEN the block is reported missing
        """
        draft = "Run this:\n\n```bash\nmake test\n```\n"
        assert _missing(draft, "Run the tests.") == ["```bash make test```"]

    def test_a_reindented_fence_is_reported(self) -> None:
        """Indentation is code: flattening a Python block changes it."""
        draft = "```py\nif x:\n    y()\n```\n"
        assert _missing(draft, "```py\nif x:\ny()\n```\n") != []

    def test_a_tab_turned_to_spaces_is_reported(self) -> None:
        """A Makefile recipe needs its tab, so the check cannot equate them."""
        draft = "```make\ntest:\n\tpytest\n```\n"
        assert _missing(draft, "```make\ntest:\n    pytest\n```\n") != []

    def test_the_last_line_of_an_unclosed_fence_is_kept(self) -> None:
        draft = "```\nfirst\nlast = 42\n"
        assert _missing(draft, "```\nfirst\nlast = 43\n") != []

    def test_a_comma_list_of_numbers_is_three_numbers(self) -> None:
        """Only thousands groups join digits across a comma."""
        assert _missing("Steps 1,2,3 ran.", "Steps 1, 2, 3 ran.") == []


class TestWhatIsNotALoss:
    """Feature: rewrites that keep every fact pass."""

    @pytest.mark.parametrize(
        ("draft", "revised"),
        [
            (
                "It's a tool, not a toy, used by 1,000 teams.",
                "It is a tool used by 1000 teams.",
            ),
            (
                "Bans cut 14-48% of the content.",
                "Bans cut from 14% to 48% of the content.",
            ),
            (
                "Run:\n\n```bash\nmake   test\n```\n",
                "Run this:\n\n```bash\nmake test\n```\n",
            ),
            ("Run:\n\n```\nfoo\u200bbar\n```\n", "Run:\n\n```\nfoobar\n```\n"),
            (
                "- step\n\n  ```py\n  if x:\n      y()\n  ```\n",
                "- step\n\n```py\nif x:\n    y()\n```\n",
            ),
            ("Per arXiv 2601.08070, bans fail.", "Bans fail (arXiv:2601.08070)."),
        ],
        ids=[
            "reworded-and-comma",
            "range",
            "fence-whitespace",
            "fence-invisible-char",
            "fence-moved-out-of-a-list",
            "arxiv-spelling",
        ],
    )
    def test_every_fact_kept_passes(self, draft: str, revised: str) -> None:
        """GIVEN a revision that rewords prose
        WHEN every number, code span, link and source survives
        THEN nothing is reported missing
        """
        assert _missing(draft, revised) == []

    def test_an_added_fact_is_reported_but_not_lost(self) -> None:
        """GIVEN a revision that adds a number the draft lacked
        WHEN the two are compared
        THEN it is listed as added and nothing is missing
        """
        result = compare("It is fast.", "It is 3x faster.")
        assert result.missing == []
        assert result.added == ["3"]

    def test_a_deliberate_deletion_can_be_allowed(self) -> None:
        """GIVEN a fix that removes a hallucinated path on purpose
        WHEN that path is allowed
        THEN it is not reported missing
        """
        draft = "Config lives in plugins/fake/missing.py today."
        assert (
            _missing(draft, "Config is set today.", allow=("plugins/fake/missing.py",))
            == []
        )


class TestCommandLine:
    """Feature: the module runs as a command between two files."""

    def _run(
        self, tmp_path: Path, draft: str, revised: str, *extra: str
    ) -> subprocess.CompletedProcess[str]:
        before, after = tmp_path / "draft.md", tmp_path / "revised.md"
        before.write_text(draft, encoding="utf-8")
        after.write_text(revised, encoding="utf-8")
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "scribe.preservation",
                str(before),
                str(after),
                *extra,
            ],
            capture_output=True,
            text=True,
            env={"PYTHONPATH": str(SRC)},
            check=False,
        )

    def test_a_loss_exits_1_and_names_the_fact(self, tmp_path: Path) -> None:
        """GIVEN a revision that dropped a number
        WHEN the command runs
        THEN it exits 1 and prints the number as missing
        """
        run = self._run(tmp_path, "It cut 48% of it.", "It cut much of it.")
        assert run.returncode == 1
        assert "missing: 48" in run.stdout

    def test_a_clean_revision_exits_0(self, tmp_path: Path) -> None:
        """GIVEN a revision that kept every fact
        WHEN the command runs
        THEN it exits 0
        """
        run = self._run(tmp_path, "It cut 48% of it.", "It removed 48% of it.")
        assert run.returncode == 0, run.stdout + run.stderr

    def test_an_allowed_loss_exits_0(self, tmp_path: Path) -> None:
        """GIVEN a revision that dropped a number on purpose
        WHEN the command runs with that number passed to --allow
        THEN it exits 0 and reports nothing missing
        """
        run = self._run(
            tmp_path, "It cut 48% of it.", "It cut much of it.", "--allow", "48"
        )
        assert run.returncode == 0, run.stdout + run.stderr
        assert "missing:" not in run.stdout
