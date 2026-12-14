#!/usr/bin/env python3
"""Deterministic pre-pass for /rust-review and /performance-review.

Runs one of pensive's analyzers over the named files and prints its
findings as JSON. The review command reads that output, then judges each
finding against the code: the pre-pass finds candidates, the model
decides which are real.

Usage:
    python3 scripts/review_prepass.py rust src/lib.rs src/main.rs
    python3 scripts/review_prepass.py performance $(git diff --name-only)

Paths resolve against ``--root`` (default: the current directory), which
is also where the Rust crate audits look for ``Cargo.toml`` and
``.cargo/config.toml``. It imports only the standard library and runs
under the system Python.
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

_SRC_DIR = Path(__file__).resolve().parents[1] / "src"


class FileContext:
    """The review context the analyzers read files through."""

    def __init__(self, root: Path, files: list[str]) -> None:
        self.root = root
        self.files = files

    def get_files(self) -> list[str]:
        return list(self.files)

    def get_file_content(self, path: str) -> str:
        """Read ``path`` under the root. A missing file raises OSError."""
        return (self.root / path).read_text(encoding="utf-8", errors="replace")


def _skills_module(name: str) -> Any:
    if str(_SRC_DIR) not in sys.path:
        sys.path.insert(0, str(_SRC_DIR))
    return importlib.import_module(f"pensive.skills.{name}")


def _has_findings(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_has_findings(v) for v in value.values())
    if isinstance(value, list):
        return bool(value)
    return False


def _rust(ctx: FileContext) -> dict[str, Any]:
    rust = _skills_module("rust_review")
    skill = rust.RustReviewSkill()
    file_keys = {s.info_key for s in rust.RUST_AUDIT_REGISTRY if s.scope == "file"}
    files: list[dict[str, Any]] = []
    for path in ctx.files:
        try:
            info = skill.analyze(ctx, path).info
        except OSError as exc:
            files.append({"file": path, "error": str(exc)})
            continue
        audits = {k: v for k, v in info.items() if k in file_keys and _has_findings(v)}
        files.append({"file": path, "audits": audits})
    crate = {k: v for k, v in skill.analyze(ctx, "").info.items() if _has_findings(v)}
    return {"analyzer": "rust", "files": files, "crate": crate}


def _performance(ctx: FileContext) -> dict[str, Any]:
    skill = _skills_module("performance_review").PerformanceReviewSkill()
    files: list[dict[str, Any]] = []
    for path in ctx.files:
        try:
            result = skill.analyze(ctx, path)
        except OSError as exc:
            files.append({"file": path, "error": str(exc)})
            continue
        files.append(
            {
                "file": path,
                "findings": [asdict(f) for f in result.issues],
                "warnings": result.warnings,
            }
        )
    return {"analyzer": "performance", "files": files}


_ANALYZERS = {"rust": _rust, "performance": _performance}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("analyzer", choices=sorted(_ANALYZERS))
    parser.add_argument("paths", nargs="+", help="Files to analyze.")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    ctx = FileContext(args.root, args.paths)
    print(json.dumps(_ANALYZERS[args.analyzer](ctx), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
