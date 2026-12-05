"""The pr-review posting docs must give commands and mappings that work.

gh pr review takes --approve, --comment or --request-changes; there is no
--event flag, so a session copying the old block failed with an unknown
flag. post_formal_review drops the id from inline comments, so a doc that
says threads map to findings by id sends /fix-pr looking for text that is
not there.
"""

from __future__ import annotations

import re
from pathlib import Path

SANCTUM = Path(__file__).resolve().parents[3]
PLAYBOOK = SANCTUM / "skills" / "pr-review-playbook" / "modules"
PHASES = SANCTUM / "command-modules" / "pr-review" / "modules"


def _flat(path: Path) -> str:
    return " ".join(path.read_text().split())


def test_no_pr_review_doc_passes_gh_an_event_flag() -> None:
    for doc in [*PLAYBOOK.glob("*.md"), *PHASES.glob("*.md")]:
        assert "--event" not in doc.read_text(), doc.name


def test_the_review_event_maps_to_a_real_gh_flag() -> None:
    phases = (PHASES / "review-workflow-phases-1-4.md").read_text()
    events = set(re.findall(r'EVENT="([^"]+)"', phases))
    assert events == {"--comment", "--request-changes", "--approve"}


def test_the_fallback_comment_uses_the_location_and_id_label() -> None:
    """GIVEN a finding that cannot post inline
    WHEN it falls back to a PR comment
    THEN it carries the label post_formal_review gives an outside finding,
    not the retired bold title and severity lines
    """
    text = _flat(PLAYBOOK / "github-comments.md")
    assert "**[B1] Issue at" not in text
    assert "Severity: BLOCKING" not in text
    assert "`src/auth.rs:45` B1 (blocking)" in text


def test_pr_bar_says_threads_map_by_location_not_id() -> None:
    text = _flat(PLAYBOOK / "pr-bar.md")
    assert "the inline threads map to findings by that id" not in text
    assert "inline threads by file and line" in text
