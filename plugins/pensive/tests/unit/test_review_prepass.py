"""The review pre-pass runs as /rust-review and /performance-review document it.

Each test runs ``scripts/review_prepass.py`` the way the command does:
``python3`` on the script path, from the reviewed repository, with no
pensive install (``-S`` keeps site-packages, and so any installed
pensive, out of the run). A finding the analyzer is known to raise on the
planted source must come out in the JSON. The last class pins the
documented commands to the script and module they name.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

_PLUGIN = Path(__file__).resolve().parents[2]
_SCRIPT = _PLUGIN / "scripts" / "review_prepass.py"
_HARDEN_CMD = 'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src" python3 -m pensive.harden'

_RUST_SRC = """\
use std::mem;

static mut COUNTER: u32 = 0;

fn leak(v: Vec<u8>) {
    mem::forget(v);
}
"""

_PY_SRC = """\
def pairs(items):
    out = []
    for a in items:
        for b in items:
            out.append((a, b))
    return out
"""


def _run(tmp_path: Path, *args: str) -> dict:
    completed = subprocess.run(
        [sys.executable, "-S", str(_SCRIPT), *args],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(completed.stdout)


class TestRustPrepass:
    """
    Feature: deterministic Rust audits before the model reads the code

    As a reviewer running /rust-review
    I want the line-level audits run first
    So that I judge their candidates instead of re-deriving them by reading
    """

    @pytest.mark.unit
    def test_planted_mem_forget_and_static_mut_are_reported(
        self, tmp_path: Path
    ) -> None:
        """
        Scenario: a Rust file with a leaked value and a mutable static
        Given src/lib.rs calls mem::forget and declares static mut
        When the pre-pass runs the rust analyzer on it
        Then both audits report a finding on the right line
        """
        (tmp_path / "src").mkdir()
        (tmp_path / "src" / "lib.rs").write_text(_RUST_SRC)

        report = _run(tmp_path, "rust", "src/lib.rs")

        (entry,) = report["files"]
        audits = entry["audits"]
        assert [i["line"] for i in audits["mem_forget"]["mem_forget_issues"]] == [6]
        assert audits["mutable_statics"], audits.keys()

    @pytest.mark.unit
    def test_audits_with_nothing_to_report_are_left_out(self, tmp_path: Path) -> None:
        """
        Scenario: a clean Rust file
        Given a file with one plain function
        When the pre-pass runs
        Then the file entry carries no audits and no crate findings
        """
        (tmp_path / "lib.rs").write_text(
            "pub fn add(a: u32, b: u32) -> u32 {\n    a + b\n}\n"
        )

        report = _run(tmp_path, "rust", "lib.rs")

        assert report["files"] == [{"file": "lib.rs", "audits": {}}]

    @pytest.mark.unit
    def test_a_missing_file_is_reported_not_raised(self, tmp_path: Path) -> None:
        """
        Scenario: a path from git diff that was deleted
        Given no file at the named path
        When the pre-pass runs
        Then the entry carries an error and the run still exits zero
        """
        report = _run(tmp_path, "rust", "gone.rs")

        (entry,) = report["files"]
        assert entry["file"] == "gone.rs"
        assert "error" in entry


class TestPerformancePrepass:
    """
    Feature: AST hot-spot scan before the model reads the code

    As a reviewer running /performance-review
    I want the Tier 1 scan's findings with file and line
    So that each one can be confirmed or dismissed against the code
    """

    @pytest.mark.unit
    def test_nested_loop_over_one_iterable_is_reported(self, tmp_path: Path) -> None:
        """
        Scenario: a quadratic pairing loop
        Given a function looping over items inside a loop over items
        When the pre-pass runs the performance analyzer on it
        Then a HIGH finding points at the inner loop's file and line
        """
        (tmp_path / "pairs.py").write_text(_PY_SRC)

        report = _run(tmp_path, "performance", "pairs.py")

        (entry,) = report["files"]
        high = [f for f in entry["findings"] if f["severity"] == "HIGH"]
        assert high, entry["findings"]
        assert {f["file"] for f in high} == {"pairs.py"}
        assert all(f["line"] in (3, 4) for f in high)


class TestBuiltinHardenDetector:
    """
    Feature: the /harden playbook runs pensive's own Python detectors

    As a user running /harden on a Python repository
    I want the built-in detectors run as the playbook documents
    So that PY01-PY20 findings arrive with their CWE and SSDF citations
    """

    @pytest.mark.unit
    def test_documented_command_reports_the_planted_findings(self) -> None:
        """
        Scenario: the planted positive control
        Given the fixture with an unsafe deserialization and an untimed child
        When the documented command runs with only PYTHONPATH set
        Then PY01 and PY10 come back with their CWE citations
        """
        fixture = _PLUGIN / "tests" / "fixtures" / "harden"
        env = {**os.environ, "PYTHONPATH": str(_PLUGIN / "src")}
        completed = subprocess.run(
            [
                sys.executable,
                "-S",
                "-m",
                "pensive.harden",
                "--path",
                str(fixture),
                "--json",
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
            env=env,
        )

        findings = json.loads(completed.stdout)["data"]["findings"]
        cited = {(f["id"], f["citation"]["cwe"]) for f in findings}
        assert cited == {("PY01", "CWE-502"), ("PY10", "CWE-400")}


class TestDocumentedInvocations:
    """The markdown names commands that exist, with arguments they accept."""

    _PREPASS_DOCS = (
        "commands/rust-review.md",
        "commands/performance-review.md",
        "skills/rust-review-playbook/SKILL.md",
        "skills/performance-review-playbook/SKILL.md",
    )
    _HARDEN_DOCS = (
        "skills/harden-playbook/SKILL.md",
        "skills/harden-playbook/modules/python-checks.md",
    )

    @pytest.mark.unit
    @pytest.mark.parametrize("doc", _PREPASS_DOCS)
    def test_review_docs_run_the_prepass_with_a_known_analyzer(self, doc: str) -> None:
        text = (_PLUGIN / doc).read_text(encoding="utf-8")
        named = re.findall(r"scripts/review_prepass\.py\"? (\w+)", text)
        assert named, f"{doc} does not run the pre-pass"
        assert set(named) <= {"rust", "performance"}, named

    @pytest.mark.unit
    @pytest.mark.parametrize("doc", _HARDEN_DOCS)
    def test_harden_docs_run_the_builtin_detector(self, doc: str) -> None:
        assert _HARDEN_CMD in (_PLUGIN / doc).read_text(encoding="utf-8")
