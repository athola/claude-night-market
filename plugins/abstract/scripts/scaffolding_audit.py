#!/usr/bin/env python3
r"""Measure whether a skill earns its context on a frontier model.

For each skill it reports what the skill costs, what it carries that a
model could not derive, and the pressure prose that
``.claude/rules/bounded-autonomy.md`` retires:

- ``description_words``: paid by every session, used or not
- ``body_words``: SKILL.md plus its modules, paid when it loads
- ``local_facts``: repo paths, shell commands and numbers, the content
  a frontier model cannot reconstruct from training
- ``pressure``: forced-process phrasing, with the line of each hit
- ``inbound_refs``: files under ``plugins/`` and ``.claude/`` that name it

The verdict takes the first that applies: ``rewrite`` (pressure prose to
turn into intent and constraints), ``fold`` (too few local facts, so it
restates general practice), ``unrouted`` (nothing names it), ``keep``.
These are prompts for a reader, not deletions: the script changes
nothing and always exits 0.

Usage::

    python3 plugins/abstract/scripts/scaffolding_audit.py plugins/
    python3 plugins/abstract/scripts/scaffolding_audit.py --summary \
        plugins/abstract/skills/skill-authoring
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

MIN_LOCAL_FACTS = 3

PRESSURE_PATTERNS = {
    # The imperative only: "STOP." or "STOP and ...". STOP as a zone or an
    # answer token (GREEN/RED/STOP, STOP or CONTINUE) is a label.
    "stop_caps": re.compile(r"\bSTOP(?:[.!]|\s+and\b)"),
    "red_flags_heading": re.compile(r"^#+\s*Red Flags", re.M),
    "you_must": re.compile(r"\bYOU MUST\b"),
    "absolutely_must": re.compile(r"\bABSOLUTELY MUST\b"),
    "no_exceptions": re.compile(r"\bNO EXCEPTIONS\b"),
    "non_negotiable": re.compile(r"\bNON-NEGOTIABLE\b"),
    "mandatory_caps": re.compile(r"\bMANDATORY\b"),
    "cannot_be_overridden": re.compile(r"cannot be overridden", re.I),
    "it_probably_does": re.compile(r"\bit probably does\b", re.I),
    "rationalization_table": re.compile(
        r"^\|\s*(Thought|Excuse|Rationali[sz]ation)s?\s*\|", re.I | re.M
    ),
}

# An all-caps rule statement such as "NO SHIPPING WITHOUT REVIEW FIRST".
# Naming a rule is not pressure; decreeing it in capitals is.
CAPS_DECREE = re.compile(
    r"^[ \t]*(?:NO|NEVER|ALWAYS)(?:[ \t]+[A-Z][A-Z'-]*){3,}[ \t]*[.!]?[ \t]*$", re.M
)

_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?", re.S)
_DESCRIPTION = re.compile(r"^description:\s*(.*?)(?=^[\w-]+:|\Z)", re.S | re.M)
_FENCE = re.compile(r"^(`{3,}|~{3,})(\w*)[^\n]*\n(.*?)^\1[`~]*[ \t]*$", re.S | re.M)
_INLINE = re.compile(r"`([^`\n]+)`")
_PATHLIKE = re.compile(r"/|\.(py|sh|md|json|toml|ya?ml|lock)$")
_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?(?![\w.])")
_SHELL = {"", "bash", "sh", "shell", "console", "zsh"}
_SKIP_DIRS = {
    ".git",
    ".venv",
    ".uv-cache",
    ".pytest_cache",
    "node_modules",
    "__pycache__",
    "htmlcov",
}


def _split(text: str) -> tuple[str, str]:
    front = _FRONTMATTER.match(text)
    if not front:
        return "", text
    return front.group(1), text[front.end() :]


def _description_words(frontmatter: str) -> int:
    found = _DESCRIPTION.search(frontmatter)
    if not found:
        return 0
    return len(found.group(1).replace("|", " ").replace(">", " ").split())


def _local_facts(body: str) -> int:
    facts = 0
    for fence in _FENCE.finditer(body):
        if fence.group(2).lower() in _SHELL:
            lines = fence.group(3).splitlines()
            facts += sum(
                1 for ln in lines if ln.strip() and not ln.lstrip().startswith("#")
            )
    prose = _FENCE.sub("", body)
    facts += sum(1 for tok in _INLINE.findall(prose) if _PATHLIKE.search(tok))
    facts += len(_NUMBER.findall(_INLINE.sub("", prose)))
    return facts


def _pressure(body: str, source: str) -> list[dict[str, Any]]:
    # Blank fences and inline code so quoted patterns do not count, but
    # keep the line breaks so a hit reports its real line.
    prose = _FENCE.sub(lambda m: "\n" * m.group(0).count("\n"), body)
    prose = _INLINE.sub("", prose)
    scans = [(name, pattern, prose) for name, pattern in PRESSURE_PATTERNS.items()]
    # A decree is often set in a fence for emphasis, so it is read there too.
    scans.append(("caps_decree", CAPS_DECREE, _INLINE.sub("", body)))
    hits = []
    for name, pattern, text in scans:
        for match in pattern.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            hits.append({"pattern": name, "file": source, "body_line": line})
    return hits


_REF = re.compile(r"(?<![\w-])[a-z0-9][a-z0-9-]*:[a-z0-9][a-z0-9-]*(?![\w-])")


@lru_cache(maxsize=4)
def _ref_index(root: Path) -> dict[str, tuple[str, ...]]:
    """Map each ``plugin:name`` token to the files that contain it."""
    index: dict[str, list[str]] = {}
    for top in ("plugins", ".claude"):
        for dirpath, dirnames, filenames in os.walk(root / top):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for filename in filenames:
                if Path(filename).suffix not in {
                    ".md",
                    ".py",
                    ".json",
                    ".yaml",
                    ".yml",
                }:
                    continue
                path = os.path.join(dirpath, filename)
                text = Path(path).read_text(errors="replace")
                for token in set(_REF.findall(text)):
                    index.setdefault(token, []).append(path)
    return {token: tuple(paths) for token, paths in index.items()}


def _inbound(skill_dir: Path, ref: str, root: Path) -> int:
    own = str(skill_dir.resolve()) + os.sep
    paths = _ref_index(root.resolve()).get(ref, ())
    return sum(1 for path in paths if not str(Path(path).resolve()).startswith(own))


def _bodies(skill_dir: Path) -> tuple[str, list[tuple[str, str]]]:
    """The SKILL.md frontmatter, and each body keyed by its relative path."""
    frontmatter, body = _split((skill_dir / "SKILL.md").read_text())
    texts = [("SKILL.md", body)]
    texts += [
        (str(p.relative_to(skill_dir)), _split(p.read_text())[1])
        for p in sorted((skill_dir / "modules").glob("*.md"))
    ]
    return frontmatter, texts


def _pressure_in(texts: list[tuple[str, str]]) -> list[dict[str, Any]]:
    return [hit for source, text in texts for hit in _pressure(text, source)]


def pressure_hits(skill_dir: Path) -> list[dict[str, Any]]:
    """Pressure hits in one skill, read without the repository index.

    The drift gate needs only this count, so it skips the inbound-reference
    scan that ``audit_skill`` runs over every file under ``plugins/``.
    """
    return _pressure_in(_bodies(skill_dir)[1])


def audit_skill(skill_dir: Path, root: Path) -> dict[str, Any]:
    """Audit one skill directory against the repository at ``root``."""
    frontmatter, texts = _bodies(skill_dir)
    ref = f"{skill_dir.parent.parent.name}:{skill_dir.name}"
    pressure = _pressure_in(texts)
    local = sum(_local_facts(text) for _, text in texts)
    inbound = _inbound(skill_dir, ref, root)
    if pressure:
        verdict = "rewrite"
    elif local < MIN_LOCAL_FACTS:
        verdict = "fold"
    elif inbound == 0:
        verdict = "unrouted"
    else:
        verdict = "keep"
    return {
        "skill": ref,
        "path": str(skill_dir),
        "description_words": _description_words(frontmatter),
        "body_words": sum(len(text.split()) for _, text in texts),
        "local_facts": local,
        "pressure": pressure,
        "inbound_refs": inbound,
        "verdict": verdict,
    }


def skill_dirs(target: Path) -> list[Path]:
    """Skill directories under ``target``, or ``target`` itself."""
    if target.name == "SKILL.md":
        return [target.parent]
    if (target / "SKILL.md").is_file():
        return [target]
    found = target.glob("**/skills/*/SKILL.md")
    # Test fixtures are shaped like skills and are not shipped.
    return sorted(p.parent for p in found if "tests" not in p.relative_to(target).parts)


def main(argv: list[str] | None = None) -> int:
    """Print one JSON row per skill, or a verdict count with ``--summary``."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "targets", nargs="+", type=Path, help="skill, plugin or plugins dir"
    )
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    parser.add_argument("--summary", action="store_true", help="print verdict counts")
    args = parser.parse_args(argv)
    dirs = sorted({d for t in args.targets for d in skill_dirs(t)})
    rows = [audit_skill(d, args.root) for d in dirs]
    rows.sort(key=lambda row: row["skill"])
    if args.summary:
        out: Any = {
            "skills": len(rows),
            "verdicts": dict(Counter(row["verdict"] for row in rows)),
            "description_words": sum(row["description_words"] for row in rows),
            "pressure_hits": sum(len(row["pressure"]) for row in rows),
        }
    else:
        out = rows
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
