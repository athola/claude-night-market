#!/usr/bin/env python3
"""Guard against SKILL.md files shipping without Exit Criteria.

``.claude/rules/skill-exit-criteria.md`` requires every SKILL.md to carry
an ``## Exit Criteria`` section. This guard counts the SKILL.md files
under ``plugins/`` that the rule governs and fails when that count rises
above the committed baseline in
``scripts/skill_exit_criteria_baseline.json``.

The baseline is now zero, so the ratchet is a hard gate: the first skill
to ship without the section fails the commit. It was built as a ratchet
because the backfill it tracked (issue #454) started at 127 files, and it
stayed a ratchet at 127 long after the count fell to 1, which is 126
skills of permission nobody meant to grant. Read a movement in the count
against the baseline, never on its own.

The rule names what it does not cover, and this guard has to agree with
it or it judges documents by a standard written for something else. See
``_is_ours``.

It is deterministic, read-only, and idempotent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PLUGINS_ROOT = REPO_ROOT / "plugins"
BASELINE_FILE = REPO_ROOT / "scripts" / "skill_exit_criteria_baseline.json"

# Matches an ATX heading (level 2 or deeper) titled "Exit Criteria".
_EXIT_CRITERIA_RE = re.compile(r"^#{2,} +Exit Criteria")
# A backtick fence's info string may not hold a backtick, so a line
# opening with a ```` inline span is not a fence.
_FENCE_RE = re.compile(r"^\s{0,3}(`{3,}(?!.*`)|~{3,})")


def has_exit_criteria(text: str) -> bool:
    """Return True when *text* has an Exit Criteria heading outside a fence.

    A heading quoted inside a fenced example is not the section. A fence
    closes only on the same character, at least as long.
    """
    fence = ""
    for line in text.splitlines():
        opener = _FENCE_RE.match(line)
        if fence:
            marker = opener.group(1) if opener else ""
            if (
                marker[:1] == fence[:1]
                and len(marker) >= len(fence)
                and not line.strip()[len(marker) :].strip()
            ):
                fence = ""
            continue
        if opener:
            fence = opener.group(1)
        elif _EXIT_CRITERIA_RE.match(line):
            return True
    return False


def evaluate_drift(current: int, baseline: int) -> tuple[bool, str]:
    """Compare the missing-count against the baseline.

    Returns (ok, message). ``ok`` is False only when the count rose above
    the baseline (a new skill without exit criteria). A drop is allowed and
    nudges the baseline downward.
    """
    if current > baseline:
        return False, (
            f"SKILL.md without Exit Criteria rose to {current} "
            f"(baseline {baseline}). Add an '## Exit Criteria' section to "
            f"the new skill (see .claude/rules/skill-exit-criteria.md), or "
            f"if this is intentional, raise max_missing_exit_criteria in "
            f"{BASELINE_FILE.name}."
        )
    if current < baseline:
        return True, (
            f"SKILL.md missing Exit Criteria dropped to {current} "
            f"(baseline {baseline}). Lower max_missing_exit_criteria in "
            f"{BASELINE_FILE.name} to lock the win."
        )
    return True, (
        f"SKILL.md missing Exit Criteria steady at {current} (baseline {baseline})."
    )


# ``docs`` is the rule's own carve-out:
# .claude/rules/skill-exit-criteria.md exempts reference documentation,
# and the one SKILL.md under a docs tree here is an example teaching
# hub-and-spoke structure, not a shipped skill. Counting it made the
# example the entire remaining backlog, and the repair would have been to
# write exit criteria into a document whose subject is something else.
_EXCLUDED_PARTS = frozenset({"docs"})


def _is_ours(relative: Path) -> bool:
    """Return True if a plugins-relative SKILL.md is this repo's to judge.

    Vendored and build-created trees are excluded by rule rather than by
    name. ``.venv`` was enumerated first; ``.uv-cache`` then appeared,
    created by ``plugins/memory-palace/Makefile`` during ``make test``
    itself, and carried a vendored ``typer`` SKILL.md into a gate that had
    just been tightened to a zero allowance. Two instances of one category
    is enough: every tree we did not author arrives under a dot-directory,
    and no SKILL.md this repository tracks sits under one.

    The path is taken relative to ``PLUGINS_ROOT`` on purpose. Reading dot
    segments off the absolute path would empty the whole surface for
    anyone whose checkout lives under a hidden directory.
    """
    if not _EXCLUDED_PARTS.isdisjoint(relative.parts):
        return False
    return not any(part.startswith(".") for part in relative.parts)


def iter_skill_files() -> list[Path]:
    """All SKILL.md files under plugins/ that the rule actually governs."""
    return [
        p
        for p in PLUGINS_ROOT.rglob("SKILL.md")
        if _is_ours(p.relative_to(PLUGINS_ROOT))
    ]


def count_missing(files: list[Path]) -> int:
    """Count SKILL.md files that lack an Exit-Criteria heading.

    Unreadable files are skipped rather than counted, so a transient read
    error never fabricates a regression.
    """
    missing = 0
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if not has_exit_criteria(text):
            missing += 1
    return missing


def _load_baseline() -> int:
    try:
        data = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
        return int(data.get("max_missing_exit_criteria", 0))
    except (OSError, ValueError):
        return 0


def main() -> int:
    """Run the ratchet guard and exit non-zero on new uncovered skills."""
    current = count_missing(iter_skill_files())
    ok, message = evaluate_drift(current, _load_baseline())
    print(f"[skill-exit-criteria-drift] {message}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
