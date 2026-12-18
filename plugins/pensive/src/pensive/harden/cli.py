"""CLI entry point for the harden detector pipeline.

Wired as ``python -m pensive.harden`` (see ``__main__.py``). The
skill's /harden command shells out to this module to collect
findings, then renders them into the user-facing report.

This is the v1 detector wiring: AST-based Python detectors only,
no proposals applied, JSON or text output. The skill's modules
document the additional pipeline phases (proposal generation,
approval gate, apply + validate). Future versions will extend the
CLI to drive those phases.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING

from ..reporting.formatters import SarifFormatter
from .scanner import list_sources, scan_directory


def _repo_root(path: Path) -> Path:
    """The git work tree holding ``path``, else ``path``.

    Code scanning matches a SARIF URI against paths from the repo root, so
    a scan of ``repo/src`` must report ``src/a.py``, not ``a.py``.
    """
    try:
        top = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return path
    return Path(top) if top else path


if TYPE_CHECKING:
    from .types import Finding


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pensive-harden",
        description=(
            "Scan a Python codebase for hardening opportunities. Emits a "
            "list of findings with CWE / NIST SSDF citations. Detector "
            "set is the v1 MVP (PY01-PY20 partial); see the harden "
            "skill's modules for the full ruleset."
        ),
    )
    p.add_argument(
        "--path",
        type=Path,
        default=Path.cwd(),
        help="Directory to scan (default: current dir).",
    )
    out = p.add_mutually_exclusive_group()
    out.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON instead of human-readable text.",
    )
    out.add_argument(
        "--sarif",
        action="store_true",
        help="Emit SARIF 2.1.0, for code-scanning upload in CI.",
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Exit 2 when any HIGH-or-above finding is reported, and 3 when a "
            "file could not be analyzed. Suitable for CI gates. A tree with "
            "no Python sources exits 3 with or without this flag."
        ),
    )
    p.add_argument(
        "--severity",
        choices=("CRITICAL", "HIGH", "MEDIUM", "LOW", "ADVISORY"),
        default="LOW",
        help="Report findings at this severity or higher (default: LOW).",
    )
    return p


_SEVERITY_RANK = {
    "ADVISORY": 0,
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}


def _filter_severity(findings: list[Finding], floor: str) -> list[Finding]:
    # PYSX marks a file the scanner could not analyze. It is ADVISORY so it
    # needs no citation, but dropping it under the floor reported a tree of
    # unparseable files as clean.
    floor_rank = _SEVERITY_RANK[floor]
    return [
        f
        for f in findings
        if f.id == "PYSX" or _SEVERITY_RANK[f.severity] >= floor_rank
    ]


def _render_text(findings: list[Finding], path: Path) -> str:
    if not findings:
        return f"harden: no findings under {path}\n"

    by_severity: dict[str, int] = dict(Counter(f.severity for f in findings))
    lines = [
        f"harden: {len(findings)} finding(s) under {path}",
        "  by severity: "
        + ", ".join(
            f"{k}={by_severity.get(k, 0)}"
            for k in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "ADVISORY")
            if by_severity.get(k, 0)
        ),
        "",
    ]
    for f in findings:
        cite = str(f.citation) if f.citation is not None else "(uncited advisory)"
        lines.append(f"[{f.severity}] {f.id} {f.file}:{f.line}")
        lines.append(f"  citation: {cite}")
        lines.append(f"  signal: {f.detection_signal}")
        if f.proposal:
            lines.append(f"  proposal: {f.proposal}")
        lines.append("")
    return "\n".join(lines)


def run_cli(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    sources = list_sources(args.path)
    findings = scan_directory(args.path)
    findings = _filter_severity(findings, args.severity)

    # Zero files is not zero findings. A typo'd path or a tree with no
    # Python produced the clean line and exit 0, including under
    # --strict, so the gate passed exactly when it had nothing to check.
    if not sources:
        _report_nothing_scanned(args)
        return 3

    if args.sarif:
        print(
            SarifFormatter().format(
                [f.to_dict() for f in findings], _repo_root(Path(args.path))
            )
        )
    elif args.json:
        payload = {
            "success": True,
            "data": {
                "path": str(args.path),
                "files_scanned": len(sources),
                "finding_count": len(findings),
                "by_severity": dict(Counter(str(f.severity) for f in findings)),
                "findings": [f.to_dict() for f in findings],
            },
        }
        print(json.dumps(payload, indent=2))
    else:
        sys.stdout.write(_render_text(findings, args.path))

    return _strict_exit_code(findings) if args.strict else 0


def _report_nothing_scanned(args: argparse.Namespace) -> None:
    """Say that no Python source was found, in the requested output format."""
    message = f"harden: nothing was scanned under {args.path}: no Python sources found"
    if args.json:
        print(
            json.dumps(
                {"success": False, "error": message, "data": {"files_scanned": 0}}
            )
        )
    elif args.sarif:
        # stdout is parsed as SARIF; an upload step must fail on the
        # exit code, not on a parse error.
        sys.stderr.write(message + "\n")
    else:
        sys.stdout.write(message + "\n")


def _strict_exit_code(findings: list[Finding]) -> int:
    """Return the --strict exit code: 2 on HIGH or above, 3 on an unscanned file.

    A file that was not analyzed (PYSX) could hold a HIGH finding, so it
    fails strict mode too. Anything else passes with 0.
    """
    if any(_SEVERITY_RANK[f.severity] >= _SEVERITY_RANK["HIGH"] for f in findings):
        return 2
    if any(f.id == "PYSX" for f in findings):
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(run_cli())
