"""The always-loaded skill, command and agent listing may only shrink.

Every session pays for each component's frontmatter ``description``
before any work starts, whether or not the component is used. That is
the always-on cost the HN thread on skill rule-breaking and arXiv
2602.11988 both point at. The ceiling is a ratchet: lower it when a
change cuts the listing, never raise it without a stated reason.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CEILING_WORDS = 7661
_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---", re.S)
_DESCRIPTION = re.compile(r"^description:\s*(.*?)(?=^[\w-]+:|\Z)", re.S | re.M)


def listing_words(root: Path = ROOT) -> int:
    """Words across every listed component description."""
    files = [
        *root.glob("plugins/*/skills/*/SKILL.md"),
        *root.glob("plugins/*/commands/*.md"),
        *root.glob("plugins/*/agents/*.md"),
    ]
    total = 0
    for path in files:
        front = _FRONTMATTER.match(path.read_text())
        found = front and _DESCRIPTION.search(front.group(1))
        if found:
            total += len(found.group(1).replace("|", " ").replace(">", " ").split())
    return total


def test_listing_stays_under_ceiling() -> None:
    """Given the ceiling, when the listing is counted, then it does not exceed it."""
    assert listing_words() <= CEILING_WORDS


def test_counter_reads_folded_and_plain_descriptions(tmp_path: Path) -> None:
    """Given plain and folded descriptions, then both count and later keys do not."""
    skill = tmp_path / "plugins" / "p" / "skills" / "s"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: s\ndescription: one two three\n---\nbody words\n"
    )
    agents = tmp_path / "plugins" / "p" / "agents"
    agents.mkdir(parents=True)
    (agents / "a.md").write_text(
        "---\ndescription: >\n  four five\nmodel: sonnet\n---\n"
    )
    assert listing_words(tmp_path) == 5
