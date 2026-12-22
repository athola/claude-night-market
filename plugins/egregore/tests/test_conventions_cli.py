"""The convention checks the quality-gate skill runs, end to end.

``skills/quality-gate/SKILL.md`` tells a session to run the convention
checks through ``scripts/conventions.py``. These tests run that entry
point and pin three gate holes it used to have: root-level files that
no ``**/`` glob matched, a blocking ``paths`` convention (C2) that was
never checked, and a verdict of "pass" over checks that did not run.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

import conventions
import pytest
from conventions import (
    DEFAULT_CODEX,
    Convention,
    Finding,
    calculate_verdict,
    check_conventions,
    main,
)

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "conventions.py"


def _c1() -> Convention:
    return Convention(
        id="C1",
        name="top-level-imports",
        description="d",
        check_type="grep",
        severity="blocking",
        grep_pattern=r"^\s+(import |from \S+ import )",
        file_globs=["**/*.py"],
        exempt_paths=["**/hooks/*.py"],
    )


class TestRootLevelGlobs:
    """A changeset from ``git diff --name-only`` is relative to the root."""

    def test_a_root_level_file_is_checked(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        Path("setup.py").write_text("def f():\n    import os\n")
        findings = check_conventions([Path("setup.py")], [_c1()])
        assert [f.severity for f in findings] == ["blocking"]

    def test_a_top_level_hooks_file_is_exempt(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.chdir(tmp_path)
        Path("hooks").mkdir()
        Path("hooks/h.py").write_text("def f():\n    import os\n")
        assert check_conventions([Path("hooks/h.py")], [_c1()]) == []


class TestPathsConvention:
    """C2 is blocking, so it has to be checked, not deferred."""

    def _c2(self) -> Convention:
        return Convention(
            id="C2",
            name="no-committed-artifacts",
            description="d",
            check_type="paths",
            severity="blocking",
            check_paths=["docs/specification.md", ".attune/"],
        )

    def test_a_forbidden_file_and_directory_are_flagged(self) -> None:
        files = [
            Path("docs/specification.md"),
            Path("./.attune/state.json"),
            Path("docs/specification.md.bak"),
            Path("src/app.py"),
        ]
        findings = check_conventions(files, [self._c2()])
        assert [(f.file.as_posix(), f.severity) for f in findings] == [
            ("docs/specification.md", "blocking"),
            (".attune/state.json", "blocking"),
        ]

    def test_c2_alone_makes_the_verdict_fix_required(self) -> None:
        findings = check_conventions([Path(".attune/x")], [self._c2()])
        assert calculate_verdict(findings).status == "fix-required"


def test_a_skipped_check_does_not_read_as_a_clean_pass() -> None:
    skipped = Finding("C1", "n", Path("pkg.py"), 0, "could not read", "skipped")
    verdict = calculate_verdict([skipped])
    assert verdict.status == "pass-with-warnings"
    assert "1 skipped" in verdict.summary


class TestMain:
    """The entry point the quality-gate skill names."""

    def test_blocking_findings_exit_one_with_a_json_verdict(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        Path("mod.py").write_text("def f():\n    import os\n")
        assert main(["--step", "code-review", "mod.py"]) == 1
        report = json.loads(capsys.readouterr().out)
        assert report["verdict"] == "fix-required"
        assert report["decision"]["chose"] == "fix-required"
        assert [f["convention_id"] for f in report["findings"]] == ["C1"]

    def test_files_are_read_from_stdin_with_a_dash(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        Path("ok.py").write_text("import os\n")
        monkeypatch.setattr(sys, "stdin", io.StringIO("ok.py\n\n"))
        assert main(["--step", "code-review", "-"]) == 0
        report = json.loads(capsys.readouterr().out)
        assert report["verdict"] == "pass"
        assert report["files_checked"] == 1

    @pytest.mark.parametrize("argv", [[], ["-"]])
    def test_no_files_is_an_error_not_a_pass(
        self,
        argv: list[str],
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """A failed ``git diff`` pipes nothing, which must not read as clean."""
        monkeypatch.setattr(sys, "stdin", io.StringIO(""))
        assert main(["--step", "code-review", *argv]) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "no files" in captured.err
        assert "git diff failed" in captured.err
        assert "only deletes files" in captured.err

    def test_a_missing_codex_is_an_error_not_a_pass(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        rc = main(["--step", "code-review", "--codex", str(tmp_path / "no.yml")])
        assert rc == 2
        assert "Codex file not found" in capsys.readouterr().err

    def test_a_missing_pyyaml_is_an_error_not_a_pass(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setattr(conventions, "yaml", None)
        assert main(["--step", "code-review", "x.py"]) == 2
        assert "PyYAML is required" in capsys.readouterr().err

    def test_the_default_codex_is_the_shipped_one(self) -> None:
        assert DEFAULT_CODEX.is_file()


def test_the_script_runs_end_to_end(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "specification.md").write_text("# spec\n")
    (tmp_path / "clean.py").write_text("import os\n")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--step", "code-review", "-"],
        input="docs/specification.md\nclean.py\n",
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )
    assert result.returncode == 1, result.stderr
    report = json.loads(result.stdout)
    assert report["verdict"] == "fix-required"
    assert {f["convention_id"] for f in report["findings"]} >= {"C2"}
