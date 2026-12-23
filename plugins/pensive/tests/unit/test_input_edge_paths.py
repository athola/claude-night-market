"""Branches reached only by unusual input: odd locations, unreadable files,
missing optional packages, and report shapes the happy-path tests never build.
"""

from __future__ import annotations

import json
import subprocess
from importlib import metadata

import pytest

import pensive
import pensive.skills as pensive_skills
from pensive.harden.cli import run_cli
from pensive.reporting import formatters
from pensive.reporting.formatters import SarifFormatter
from pensive.skills.base import AnalysisResult, BaseReviewSkill
from pensive.skills.performance_review import PerformanceReviewSkill


class _Context:
    """Review context backed by a dict; ``broken`` paths raise on read."""

    def __init__(
        self,
        files: dict[str, str],
        broken: tuple[str, ...] = (),
        default_error: type[Exception] | None = None,
    ) -> None:
        self._files = files
        self._broken = broken
        self._default_error = default_error

    def get_files(self) -> list[str]:
        return [*self._broken, *self._files]

    def get_file_content(self, path: str) -> str:
        if path == "" and self._default_error is not None:
            raise self._default_error("no default file")
        if path in self._broken:
            raise OSError(f"cannot read {path}")
        return self._files.get(path, "")


class TestSarifLocations:
    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("location", "uri", "line"),
        [
            ("src/a.py:42", "src/a.py", 42),
            ("src/a.py:abc", "src/a.py", 1),
            ("src/a.py", "src/a.py", 1),
        ],
    )
    def test_location_is_split_into_uri_and_start_line(
        self, location: str, uri: str, line: int
    ) -> None:
        sarif = json.loads(SarifFormatter().format([{"location": location}]))
        physical = sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
        assert physical["artifactLocation"]["uri"] == uri
        assert physical["region"]["startLine"] == line

    @pytest.mark.unit
    def test_tool_version_falls_back_to_module_version_when_not_installed(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def not_installed(name: str) -> str:
            raise metadata.PackageNotFoundError(name)

        monkeypatch.setattr(formatters.metadata, "version", not_installed)
        sarif = json.loads(SarifFormatter().format([]))
        assert sarif["runs"][0]["tool"]["driver"]["version"] == formatters.__version__


class TestLazyPackageExports:
    @pytest.mark.unit
    def test_unknown_attribute_raises_attribute_error(self) -> None:
        with pytest.raises(AttributeError, match="no_such_export"):
            _ = pensive.no_such_export

    @pytest.mark.unit
    def test_dir_lists_lazy_exports(self) -> None:
        assert set(pensive._EXPORTS) <= set(dir(pensive))


def test_sarif_preserves_harden_file_and_line() -> None:
    """Harden findings carry file/line/detection_signal, not location/issue,
    and every result came out as unknown:1 with no message (PEN-9).
    """
    finding = {
        "id": "PY02",
        "severity": "HIGH",
        "file": "a.py",
        "line": 2,
        "detection_signal": "yaml.load without SafeLoader",
    }
    report = json.loads(SarifFormatter().format([finding], "."))
    result = report["runs"][0]["results"][0]
    location = result["locations"][0]["physicalLocation"]
    assert location["artifactLocation"]["uri"] == "a.py"
    assert location["region"]["startLine"] == 2
    assert result["message"]["text"] == "yaml.load without SafeLoader"
    assert result["level"] == "error"


def test_sarif_rule_describes_a_harden_finding_by_its_detection_signal() -> None:
    """The rule read only ``issue``, which harden findings lack, so every
    harden rule's shortDescription was "No description".
    """
    finding = {
        "id": "PY02",
        "severity": "HIGH",
        "file": "a.py",
        "line": 2,
        "detection_signal": "yaml.load without SafeLoader",
    }
    report = json.loads(SarifFormatter().format([finding], "."))
    (rule,) = report["runs"][0]["tool"]["driver"]["rules"]
    assert rule["shortDescription"]["text"] == "yaml.load without SafeLoader"


def test_harden_sarif_flag_emits_a_sarif_report(tmp_path, capsys) -> None:
    """SarifFormatter had no caller, so no CI could consume harden (PEN-9)."""
    (tmp_path / "a.py").write_text("import yaml\nyaml.load(open('f'))\n")
    run_cli(["--path", str(tmp_path), "--sarif"])
    report = json.loads(capsys.readouterr().out)
    assert report["version"] == "2.1.0"
    uris = [
        r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        for r in report["runs"][0]["results"]
    ]
    assert any(uri.endswith("a.py") for uri in uris)


def test_harden_sarif_of_a_subdirectory_is_relative_to_the_repo_root(
    tmp_path, capsys
) -> None:
    """Scanning repo/src must give src/a.py, the path code scanning knows."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text("import yaml\nyaml.load(open('f'))\n")
    run_cli(["--path", str(src), "--sarif"])
    report = json.loads(capsys.readouterr().out)
    uris = {
        r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        for r in report["runs"][0]["results"]
    }
    assert uris == {"src/a.py"}


def test_harden_sarif_of_a_relative_path_is_relative_to_the_repo_root(
    tmp_path, capsys, monkeypatch
) -> None:
    """--path . from inside src wrote a.py: only absolute paths were mapped."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text("import yaml\nyaml.load(open('f'))\n")
    monkeypatch.chdir(src)
    run_cli(["--path", ".", "--sarif"])
    report = json.loads(capsys.readouterr().out)
    uris = {
        r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
        for r in report["runs"][0]["results"]
    }
    assert uris == {"src/a.py"}


def test_sarif_uri_is_relative_to_the_scanned_repo(tmp_path) -> None:
    """Code scanning matches results to repo files only by relative URI."""
    finding = {"id": "PY02", "file": str(tmp_path / "pkg" / "a.py"), "line": 3}
    sarif = json.loads(SarifFormatter().format([finding], tmp_path))
    location = sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]

    assert location["artifactLocation"]["uri"] == "pkg/a.py"
    assert sarif["runs"][0]["tool"]["driver"]["rules"][0]["name"] == "PY02"


@pytest.mark.unit
@pytest.mark.parametrize("skill", [BaseReviewSkill(), PerformanceReviewSkill()])
def test_analyze_accepts_file_path_by_keyword_on_every_skill(skill: object) -> None:
    """Bug, Rust and Performance name it ``file_path``; the base must too.

    A caller writing ``analyze(ctx, file_path=...)`` hit TypeError on the
    skills that inherit the base signature.
    """
    result = skill.analyze(_Context({}), file_path="app.py")
    assert isinstance(result, AnalysisResult)


@pytest.mark.unit
def test_performance_review_skill_is_exported_like_its_siblings() -> None:
    """``from pensive import RustReviewSkill`` worked; Performance raised."""
    assert "PerformanceReviewSkill" in pensive.__all__
    assert "PerformanceReviewSkill" in pensive_skills.__all__
    assert pensive.PerformanceReviewSkill is PerformanceReviewSkill
