#!/usr/bin/env python3
"""Block new pressure prose in shipped skills.

``abstract:scaffolding-audit`` counts the forced-process phrasing that
``.claude/rules/bounded-autonomy.md`` retires: decrees in capitals,
rationalization tables, all-caps intensifiers. This guard fails a commit
when any skill under ``plugins/`` carries more hits than
``scripts/scaffolding_pressure_baseline.json`` allows. A skill the
baseline does not list is allowed none, so a new skill ships clean.

The baseline only falls. ``--update`` rewrites it to the current counts,
and refuses while any skill is over its allowance.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parent.parent
BASELINE_FILE = REPO_ROOT / "scripts" / "scaffolding_pressure_baseline.json"
_SCANNER = REPO_ROOT / "plugins" / "abstract" / "scripts" / "scaffolding_audit.py"


def _scanner() -> ModuleType:
    spec = importlib.util.spec_from_file_location("scaffolding_audit", _SCANNER)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the scanner at {_SCANNER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault("scaffolding_audit", module)
    spec.loader.exec_module(module)
    return module


def current_counts(root: Path) -> dict[str, int]:
    """Pressure hits per shipped skill, keyed ``plugin:name``."""
    scanner = _scanner()
    return {
        row["skill"]: len(row["pressure"])
        for row in (
            scanner.audit_skill(d, root) for d in scanner.skill_dirs(root / "plugins")
        )
    }


def load_baseline() -> dict[str, int]:
    """Allowed pressure hits per skill."""
    return dict(json.loads(BASELINE_FILE.read_text())["max_pressure_hits"])


def evaluate(current: dict[str, int], baseline: dict[str, int]) -> list[str]:
    """One message per skill whose hits exceed its allowance."""
    return [
        f"{skill}: {hits} pressure hits, allowed {baseline.get(skill, 0)}"
        for skill, hits in sorted(current.items())
        if hits > baseline.get(skill, 0)
    ]


def main(argv: list[str] | None = None) -> int:
    """Exit 1 when a skill gained pressure prose, else 0."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--update", action="store_true", help="lower the baseline to the current counts"
    )
    args = parser.parse_args(argv)
    current = current_counts(REPO_ROOT)
    problems = evaluate(current, load_baseline())
    if problems:
        print("Pressure prose rose in these skills:", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print(
            "Restate each hit as intent, a constraint, or an exit criterion. "
            "Find them with: python3 plugins/abstract/scripts/scaffolding_audit.py "
            "<skill dir>",
            file=sys.stderr,
        )
        return 1
    if args.update:
        data = json.loads(BASELINE_FILE.read_text())
        data["max_pressure_hits"] = {s: n for s, n in sorted(current.items()) if n}
        BASELINE_FILE.write_text(json.dumps(data, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
