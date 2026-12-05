"""The summary body lives once; github-comments shows only the gh call.

The same worked summary was added near-verbatim to github-comments.md
and to Step 11 of review-workflow-phases-1-4.md, which tests pin as the
posted body. Two copies of an example drift: the copy here already had
shorter file paths and one finding fewer.
"""

from __future__ import annotations

from pathlib import Path

SANCTUM = Path(__file__).resolve().parents[3]
GITHUB_COMMENTS = (
    SANCTUM / "skills" / "pr-review-playbook" / "modules" / "github-comments.md"
)


def test_github_comments_points_at_the_summary_instead_of_copying_it() -> None:
    """GIVEN the gh api patterns module.

    WHEN it shows how to submit a review with a summary
    THEN it names where the body is defined and carries no copy of it
    """
    text = " ".join(GITHUB_COMMENTS.read_text().split())
    assert "expired token gets a 401" not in text
    assert "modules/pr-bar.md" in text
    assert "review-workflow-phases-1-4.md" in text
