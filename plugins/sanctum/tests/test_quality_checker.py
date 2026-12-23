"""Tests for quality_checker.py script."""

from __future__ import annotations

import argparse
import ast
import importlib.abc
import importlib.util
import json
import runpy
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from types import ModuleType
from unittest.mock import patch

import pytest

SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "quality_checker.py"


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "sanctum_quality_checker", SCRIPT_PATH
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sanctum_quality_checker"] = module
    spec.loader.exec_module(module)
    return module


def _good_test_file(tmp_path: Path) -> Path:
    """A test file that scores well on quality."""
    p = tmp_path / "test_good.py"
    p.write_text(
        '"""Good test module covering high quality patterns."""\n'
        "import pytest\n"
        "\n"
        "def test_addition_returns_sum():\n"
        '    """Test addition.\n'
        "\n"
        "    GIVEN two integers\n"
        "    WHEN they are added\n"
        "    THEN the result is the arithmetic sum\n"
        "    AND the operation is commutative\n"
        '    """\n'
        "    assert 1 + 1 == 2\n"
        "    assert 2 + 1 == 3\n"
        "\n"
        "def test_subtraction_returns_difference():\n"
        '    """Test subtraction.\n'
        "\n"
        "    GIVEN two integers\n"
        "    WHEN one is subtracted from the other\n"
        "    THEN the result is the difference\n"
        "    AND ordering matters\n"
        '    """\n'
        "    assert 3 - 1 == 2\n"
        "    assert 1 - 3 == -2\n"
    )
    return p


def _fake_passing_pytest(monkeypatch, qc) -> None:
    """Answer the checker's pytest subprocess with a passing run.

    Faking subprocess.run, not run_dynamic_validation, keeps the checker's
    own command building and report parsing inside the test.
    """

    def _passing(cmd, **_kwargs):
        return qc.subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(qc.subprocess, "run", _passing)


def _bad_test_file(tmp_path: Path) -> Path:
    """A test file with several quality problems."""
    p = tmp_path / "test_bad.py"
    p.write_text(
        "def test_x():\n"  # short name
        "    pass\n"  # no assertion
        "\n"
        "def test_vague():\n"
        "    result = 5\n"
        "    assert result\n"  # existence-only assertion (TR-001)
    )
    return p


# ---------------------- enum and dataclass ----------------------


def test_quality_level_enum_values():
    qc = _load_script()
    assert qc.QualityLevel.EXCELLENT.value == "excellent"
    assert qc.QualityLevel.POOR.value == "poor"


def test_quality_issue_dataclass_defaults():
    qc = _load_script()
    issue = qc.QualityIssue("error", "structure", "msg")
    assert issue.severity == "error"
    assert issue.line_number is None
    assert issue.suggestion is None


# ---------------------- static analysis ----------------------


def test_static_analysis_missing_file_records_error(tmp_path):
    qc = _load_script()
    checker = qc.TestQualityChecker(tmp_path / "nope.py")
    out = checker.run_static_analysis()
    assert any(
        i.message.startswith("Test file not found") for i in out["structure_issues"]
    )


def test_static_analysis_syntax_error_records_error(tmp_path):
    qc = _load_script()
    f = tmp_path / "broken.py"
    f.write_text("def : :: \n")
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("Syntax error" in i.message for i in out["structure_issues"])


def test_static_analysis_no_test_functions_warns(tmp_path):
    qc = _load_script()
    f = tmp_path / "test_empty.py"
    f.write_text("# nothing here\n")
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any(i.message == "No test functions found" for i in out["structure_issues"])


def test_static_analysis_no_imports_warns(tmp_path):
    qc = _load_script()
    f = tmp_path / "test_no_imports.py"
    f.write_text("def test_foo():\n    assert True\n")
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any(
        i.message.startswith("No imports found") for i in out["structure_issues"]
    )


def test_static_analysis_short_name_flagged(tmp_path):
    qc = _load_script()
    f = tmp_path / "test_short.py"
    f.write_text("import pytest\ndef test_x():\n    assert True\n")
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("too short" in i.message for i in out["naming_issues"])


def test_static_analysis_missing_assertion_flagged(tmp_path):
    qc = _load_script()
    f = tmp_path / "test_no_assert.py"
    f.write_text("import pytest\n\ndef test_does_a_thing_without_assert():\n    pass\n")
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("no assertions" in i.message for i in out["assertion_issues"])


def test_pytest_raises_block_counts_as_assertion(tmp_path):
    """A test asserting only via ``pytest.raises`` is not flagged empty.

    GIVEN a test that asserts behavior solely with ``pytest.raises``
    WHEN the static analyzer checks assertion quality
    THEN the test is not reported as having no assertions
    AND the context manager is recognized as a real assertion
    """
    qc = _load_script()
    f = tmp_path / "test_raises_only.py"
    f.write_text(
        "import pytest\n\n"
        "def test_rejects_bad_input():\n"
        "    with pytest.raises(ValueError):\n"
        "        raise ValueError('bad')\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert not any("no assertions" in i.message for i in out["assertion_issues"])


def test_static_analysis_vague_assertion_flagged(tmp_path):
    qc = _load_script()
    f = _bad_test_file(tmp_path)
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("Vague assertion" in i.message for i in out["assertion_issues"])


def test_static_analysis_bdd_missing_keywords(tmp_path):
    qc = _load_script()
    f = tmp_path / "test_bdd.py"
    f.write_text(
        "import pytest\n\n"
        "def test_some_thing_behavior():\n"
        '    """No BDD keywords here."""\n'
        "    assert True\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("missing BDD" in i.message for i in out["bdd_compliance"])


def test_bdd_check_detects_missing_keywords_in_single_quoted_docstring(tmp_path):
    """AST-based BDD check flags missing keywords even for single-quoted docstrings."""
    qc = _load_script()
    f = tmp_path / "test_single_quote.py"
    f.write_text(
        "import pytest\n\n"
        "def test_some_thing_behavior():\n"
        "    'No BDD keywords here.'\n"
        "    assert True\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("missing BDD" in i.message for i in out["bdd_compliance"])


def test_static_analysis_documentation_lacks_module_docstring(tmp_path):
    qc = _load_script()
    f = tmp_path / "test_docs.py"
    f.write_text("import pytest\n\ndef test_some_thing_behavior():\n    assert True\n")
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("module docstring" in i.message for i in out["documentation"])


@pytest.mark.parametrize(
    ("preamble", "label"),
    [
        ("# ruff: noqa: D101,D102\n", "ruff file-level noqa"),
        ("#!/usr/bin/env python3\n", "shebang"),
        ("# -*- coding: utf-8 -*-\n", "coding declaration"),
        ("\n\n", "leading blank lines"),
    ],
    ids=["ruff_noqa", "shebang", "coding_declaration", "blank_lines"],
)
def test_a_module_docstring_behind_a_preamble_line_still_counts(
    tmp_path, preamble, label
):
    """GIVEN a module whose docstring is preceded by a preamble line.

    WHEN the file is analyzed
    THEN no missing-module-docstring finding is raised

    The check was `content.startswith('\"\"\"')`, so a `# ruff: noqa`
    directive or a shebang above the docstring cost the file five
    points for documentation it actually had. Two of sanctum's own
    notify test files were scored that way.
    """
    qc = _load_script()
    f = tmp_path / "test_preamble.py"
    f.write_text(
        preamble + '"""This module is documented despite the preamble."""\n'
        "\n"
        "def test_some_thing_behavior():\n"
        "    assert True\n"
    )

    out = qc.TestQualityChecker(f).run_static_analysis()

    assert not [i for i in out["documentation"] if "module docstring" in i.message], (
        label
    )


def test_a_module_whose_first_string_is_not_a_docstring_is_still_flagged(tmp_path):
    """GIVEN a module with no docstring but a string literal in the body.

    WHEN the file is analyzed
    THEN the missing-module-docstring finding is still raised

    The counterpart, so the fix above is a docstring check and not a
    check for the word `\"\"\"` appearing anywhere near the top.
    """
    qc = _load_script()
    f = tmp_path / "test_no_doc.py"
    f.write_text(
        "import pytest\n"
        '\nNOT_A_DOCSTRING = """just a constant"""\n'
        "\ndef test_some_thing_behavior():\n"
        "    assert True\n"
    )

    out = qc.TestQualityChecker(f).run_static_analysis()

    assert any("module docstring" in i.message for i in out["documentation"])


# ---------------------- metrics ----------------------


def test_calculate_metrics_missing_file_returns_zeros(tmp_path):
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path / "nope.py")
    m = c.calculate_metrics()
    assert m["test_count"] == 0
    assert m["assertion_count"] == 0


def test_calculate_metrics_syntax_error_returns_zeros(tmp_path):
    qc = _load_script()
    f = tmp_path / "broken.py"
    f.write_text("not :: valid\n")
    c = qc.TestQualityChecker(f)
    m = c.calculate_metrics()
    assert m["test_count"] == 0


def test_calculate_metrics_counts_files_it_could_not_parse(tmp_path):
    qc = _load_script()
    (tmp_path / "test_broken.py").write_text("not :: valid\n")
    _good_test_file(tmp_path)
    c = qc.TestQualityChecker(tmp_path)
    m = c.calculate_metrics()
    assert m["unparseable_files"] == 1
    assert m["test_count"] == 2


def test_calculate_metrics_counts_tests_and_assertions(tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)
    c = qc.TestQualityChecker(f)
    m = c.calculate_metrics()
    assert m["test_count"] == 2
    assert m["assertion_count"] >= 4
    assert m["average_test_length"] > 0
    assert m["complexity_score"] >= 1
    assert m["documentation_ratio"] > 0


def test_calculate_complexity_counts_branches():
    qc = _load_script()
    tree = ast.parse(
        "def f(x):\n"
        "    if x:\n"
        "        for i in range(2):\n"
        "            pass\n"
        "    return x and (x or 1)\n"
    )
    c = qc.TestQualityChecker(Path("/tmp"))  # noqa: S108 - test fixture path, not user input
    score = c._calculate_complexity(tree)
    # base 1 + If 1 + For 1 + 2 BoolOps with 2 values each = 1+1+1+1+1 = 5
    assert score >= 5


# ---------------------- score, level, and recommendations ----------------------


def test_determine_quality_level_thresholds(tmp_path):
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    assert c._determine_quality_level(95) == qc.QualityLevel.EXCELLENT
    assert c._determine_quality_level(85) == qc.QualityLevel.GOOD
    assert c._determine_quality_level(75) == qc.QualityLevel.FAIR
    assert c._determine_quality_level(50) == qc.QualityLevel.POOR


def test_calculate_overall_score_clamps_to_range(tmp_path):
    """The score never leaves [0, 100], however bad or good the file.

    The invariant is preserved from the original test. The input was
    revised (TR-001). Category budgets mean one category repeated fifty
    times no longer reaches the floor, so the floor case is now a file
    that is bad in every category, and the ceiling case was added.
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    # Bad in every category, with a failing run and no tests: past the floor
    err = qc.QualityIssue("error", "structure", "x")
    results = {
        "static_analysis": {
            "structure_issues": [err] * 50,
            "naming_issues": [err] * 50,
            "assertion_issues": [err] * 50,
            "bdd_compliance": [err] * 50,
            "documentation": [err] * 50,
        },
        "dynamic_validation": {
            "execution_result": 1,
            "test_duration": 0,
            "failures": ["boom"],
            "errors": [],
            "skipped": 0,
            "passed": 0,
        },
        "metrics": {
            "test_count": 0,
            "assertion_count": 0,
            "average_test_length": 0,
            "complexity_score": 0,
            "documentation_ratio": 0,
        },
    }
    score = c._calculate_overall_score(results)
    assert score == 0

    clean = {
        "static_analysis": {
            "structure_issues": [],
            "naming_issues": [],
            "assertion_issues": [],
            "bdd_compliance": [],
            "documentation": [],
        },
        "dynamic_validation": {
            "execution_result": 0,
            "test_duration": 0,
            "failures": [],
            "errors": [],
            "skipped": 0,
            "passed": 4,
        },
        "metrics": {
            "test_count": 4,
            "assertion_count": 8,
            "average_test_length": 5,
            "complexity_score": 1,
            "documentation_ratio": 1.0,
        },
    }
    assert c._calculate_overall_score(clean) == 100


def test_passing_tests_not_penalized_for_coverage_gate_exit(tmp_path):
    """A nonzero pytest exit with no failures does not cost the run points.

    GIVEN a result where every test passed but pytest exited nonzero
        (for example because a coverage threshold was not met)
    WHEN the overall score is calculated
    THEN no execution penalty is applied
    AND a clean run scores the full 100
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    results = {
        "static_analysis": {
            "structure_issues": [],
            "naming_issues": [],
            "assertion_issues": [],
            "bdd_compliance": [],
            "documentation": [],
        },
        "dynamic_validation": {
            "execution_result": 1,
            "test_duration": 0,
            "failures": [],
            "errors": [],
            "skipped": 0,
            "passed": 5,
        },
        "metrics": {
            "test_count": 5,
            "assertion_count": 5,
            "average_test_length": 10,
            "complexity_score": 0,
            "documentation_ratio": 1.0,
        },
    }
    score = c._calculate_overall_score(results)
    assert score == 100


def test_real_test_failures_still_penalized(tmp_path):
    """Genuine test failures still incur the execution penalty.

    GIVEN a result that records an actual test failure
    WHEN the overall score is calculated
    THEN the execution penalty is applied
    AND the score drops below a clean run
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    results = {
        "static_analysis": {
            "structure_issues": [],
            "naming_issues": [],
            "assertion_issues": [],
            "bdd_compliance": [],
            "documentation": [],
        },
        "dynamic_validation": {
            "execution_result": 1,
            "test_duration": 0,
            "failures": ["test_x failed"],
            "errors": [],
            "skipped": 0,
            "passed": 4,
        },
        "metrics": {
            "test_count": 5,
            "assertion_count": 5,
            "average_test_length": 10,
            "complexity_score": 0,
            "documentation_ratio": 1.0,
        },
    }
    score = c._calculate_overall_score(results)
    assert score <= 80


def test_parse_report_usage_error_is_not_a_failure(tmp_path):
    """A missing report with a usage-error exit code is not a failure.

    GIVEN no JSON report and a pytest usage-error return code (4),
        as happens when the json-report plugin is not installed
    WHEN the report is parsed with that fallback return code
    THEN no synthetic failure or error is recorded
    AND the run is treated as unmeasured rather than failed
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    parsed = c._parse_test_report(str(tmp_path / "missing.json"), fallback_returncode=4)
    assert parsed["failures"] == 0
    assert parsed["errors"] == 0


@pytest.mark.parametrize(
    ("returncode", "stdout"),
    [
        (0, "ss\n2 skipped in 0.01s\n"),
        (1, "/usr/bin/python3: No module named pytest\n"),
        (0, ""),
    ],
    ids=["all-skipped", "no-pytest", "silent"],
)
def test_a_run_without_counts_is_inconclusive(tmp_path, returncode, stdout):
    """No test passed or failed, so neither is claimed.

    GIVEN no JSON report and output with no passed, failed or error count
    WHEN the report is parsed
    THEN the run is inconclusive, with no synthetic pass or failure
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    parsed = c._parse_test_report(
        str(tmp_path / "missing.json"), fallback_returncode=returncode, stdout=stdout
    )
    assert parsed["inconclusive"] is True
    assert (parsed["passed"], parsed["failures"], parsed["errors"]) == (0, 0, 0)


def test_a_run_of_only_setup_errors_is_an_error(tmp_path):
    """
    GIVEN every test errored in a fixture, so pytest exits 1 with no failure
    WHEN the report is parsed from the summary line
    THEN the errors are counted and the run is not called inconclusive
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    parsed = c._parse_test_report(
        None, fallback_returncode=1, stdout="ERROR t.py::a\n2 errors in 0.02s\n"
    )
    assert parsed == {"passed": 0, "failures": 0, "errors": 2, "skipped": 0}


def test_generate_recommendations_covers_branches(tmp_path):
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    issue = qc.QualityIssue("warning", "x", "y")
    results = {
        "static_analysis": {
            "structure_issues": [issue],
            "naming_issues": [issue],
            "assertion_issues": [issue],
            "bdd_compliance": [issue],
            "documentation": [issue],
        },
        "dynamic_validation": {
            "execution_result": 1,
            "test_duration": 999,
            "failures": ["test_x failed"],
            "errors": [],
            "skipped": 0,
            "passed": 0,
        },
        "metrics": {
            "test_count": 1,
            "assertion_count": 0,
            "average_test_length": 999,
            "complexity_score": 0,
            "documentation_ratio": 0,
        },
    }
    recs = c._generate_recommendations(results)
    joined = "|".join(recs)
    assert "structural issues" in joined.lower()
    assert "snake_case" in joined.lower() or "descriptive" in joined.lower()
    assert "assertions" in joined.lower()
    assert "bdd" in joined.lower() or "given" in joined.lower()
    assert "documentation" in joined.lower()
    assert "failing tests" in joined.lower()
    assert "performance" in joined.lower() or "quickly" in joined.lower()
    assert "long tests" in joined.lower() or "smaller" in joined.lower()


def _clean_results(dynamic: dict) -> dict:
    """Results with no static issues and clean metrics, parameterized dynamic."""
    return {
        "static_analysis": {
            "structure_issues": [],
            "naming_issues": [],
            "assertion_issues": [],
            "bdd_compliance": [],
            "documentation": [],
        },
        "dynamic_validation": dynamic,
        "metrics": {
            "test_count": 5,
            "assertion_count": 5,
            "average_test_length": 10,
            "complexity_score": 0,
            "documentation_ratio": 1.0,
        },
    }


def test_recommendations_omit_fix_tests_when_only_exit_code_nonzero(tmp_path):
    """A coverage-gate failure (nonzero exit, no failures) gives no fix-tests rec.

    GIVEN a run with execution_result=1 but empty failures and errors
        (the coverage gate failed while every test passed)
    WHEN recommendations are generated
    THEN 'Fix failing tests' is absent
    AND this is the exact regression the failures/errors gating prevents
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    results = _clean_results(
        {
            "execution_result": 1,
            "test_duration": 0,
            "failures": [],
            "errors": [],
            "skipped": 0,
            "passed": 5,
        }
    )
    recs = c._generate_recommendations(results)
    joined = "|".join(recs).lower()
    assert "fix failing tests" not in joined


def test_inconclusive_run_is_surfaced_in_score_and_recommendations(tmp_path):
    """An inconclusive run (pytest exit >= 2) is penalized and flagged.

    GIVEN a dynamic result carrying the inconclusive flag (a crashed or
        uncollectable suite) with no recorded failures or errors
    WHEN the score and recommendations are computed
    THEN the score is penalized below a clean pass
    AND a recommendation surfaces the inconclusive run
    AND the misleading 'Fix failing tests' message is not emitted
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    results = _clean_results(
        {
            "execution_result": 4,
            "test_duration": 0,
            "failures": [],
            "errors": [],
            "skipped": 0,
            "passed": 0,
            "inconclusive": True,
        }
    )
    score = c._calculate_overall_score(results)
    assert score <= 80
    recs = c._generate_recommendations(results)
    joined = "|".join(recs).lower()
    assert "inconclusive" in joined
    assert "fix failing tests" not in joined


def test_parse_report_inconclusive_flag_set_for_exit_two_plus(tmp_path):
    """A missing report with exit >= 2 carries the inconclusive flag.

    GIVEN no JSON report and a pytest exit code of 2 (interrupted)
    WHEN the report is parsed with that fallback return code
    THEN the result is flagged inconclusive
    AND no synthetic failure or error is recorded
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path)
    parsed = c._parse_test_report(str(tmp_path / "missing.json"), fallback_returncode=2)
    assert parsed.get("inconclusive") is True
    assert parsed["failures"] == 0
    assert parsed["errors"] == 0


# ---------------------- run_full_validation ----------------------


def test_run_full_validation_produces_score(tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)
    c = qc.TestQualityChecker(f)
    results = c.run_full_validation()
    assert "quality_score" in results
    assert "quality_level" in results
    assert isinstance(results["quality_score"], int)


# ---------------------- format_report ----------------------


def test_format_report_renders_sections(tmp_path):
    qc = _load_script()
    fake_results = {
        "quality_score": 88,
        "quality_level": "good",
        "dynamic_validation": {
            "passed": 5,
            "failures": 0,
            "errors": [],
            "test_duration": 0.4,
        },
        "metrics": {
            "test_count": 5,
            "assertion_count": 12,
            "average_test_length": 6.4,
            "documentation_ratio": 0.3,
        },
        "recommendations": ["one", "two"],
    }
    out = qc.format_report(fake_results)
    assert "Test Quality Report" in out
    assert "Overall Quality Score: 88" in out
    assert "1. one" in out
    assert "2. two" in out


# ---------------------- main CLI ----------------------


def test_main_no_args_prints_help(monkeypatch, capsys):
    qc = _load_script()
    monkeypatch.setattr(sys, "argv", ["quality_checker.py"])
    qc.main()
    out = capsys.readouterr().out
    assert "Check test quality" in out


def test_main_check_missing_path_writes_error(monkeypatch, capsys, tmp_path):
    qc = _load_script()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quality_checker.py",
            "--check",
            str(tmp_path / "missing.py"),
            "--output-json",
        ],
    )
    # A missing test path is a failed check, so it must exit nonzero as well as
    # emit the error envelope. Emitting the envelope and exiting 0 let callers
    # that read the status treat a missing path as a passing run.
    with pytest.raises(SystemExit) as excinfo:
        qc.main()
    assert excinfo.value.code == 1
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload.get("success") is False


def test_main_check_human_output_to_stdout(monkeypatch, capsys, tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)

    _fake_passing_pytest(monkeypatch, qc)
    monkeypatch.setattr(
        sys,
        "argv",
        ["quality_checker.py", "--check", str(f)],
    )
    qc.main()
    out = capsys.readouterr().out
    assert "Test Quality Report" in out


def test_main_check_writes_to_output_file(monkeypatch, tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)
    out_file = tmp_path / "report.txt"

    _fake_passing_pytest(monkeypatch, qc)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quality_checker.py",
            "--check",
            str(f),
            "--output",
            str(out_file),
        ],
    )
    qc.main()
    assert out_file.exists()
    assert "Test Quality Report" in out_file.read_text()


def test_main_check_json_to_stdout(monkeypatch, capsys, tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)

    _fake_passing_pytest(monkeypatch, qc)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quality_checker.py",
            "--check",
            str(f),
            "--output-json",
        ],
    )
    qc.main()
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload.get("success") is True
    assert "data" in payload


def test_main_check_json_to_output_file(monkeypatch, tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)
    out_file = tmp_path / "report.json"

    _fake_passing_pytest(monkeypatch, qc)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "quality_checker.py",
            "--check",
            str(f),
            "--output",
            str(out_file),
            "--output-json",
        ],
    )
    qc.main()
    payload = json.loads(out_file.read_text())
    assert payload["success"] is True


def test_main_handles_internal_exception(monkeypatch, capsys, tmp_path):
    qc = _load_script()
    f = _good_test_file(tmp_path)

    def _boom(self):  # noqa: ARG001 - test stub matches mocked interface
        raise RuntimeError("explode")

    monkeypatch.setattr(qc.TestQualityChecker, "run_full_validation", _boom)
    monkeypatch.setattr(
        sys,
        "argv",
        ["quality_checker.py", "--check", str(f), "--output-json"],
    )
    # A crash mid-check still emits the error envelope, but it must also exit
    # nonzero. Swallowing the exception and exiting 0 made an aborted check
    # indistinguishable from a passing one.
    with pytest.raises(SystemExit) as excinfo:
        qc.main()
    assert excinfo.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["success"] is False


def test_run_dynamic_validation_runs_against_self(tmp_path):
    """Smoke test of dynamic validation against a real (passing) test file."""
    qc = _load_script()
    f = tmp_path / "test_truth.py"
    f.write_text('"""Truth test."""\ndef test_truth():\n    assert True\n')
    c = qc.TestQualityChecker(f)
    out = c.run_dynamic_validation()
    assert "execution_result" in out
    assert "test_duration" in out


def test_pytest_warns_block_counts_as_assertion(tmp_path):
    """A test asserting only via ``pytest.warns`` is not flagged empty.

    GIVEN a test that asserts behavior solely with ``pytest.warns``
    WHEN the static analyzer checks assertion quality
    THEN the test is not reported as having no assertions
    AND the warns context manager is recognized like raises
    """
    qc = _load_script()
    f = tmp_path / "test_warns_only.py"
    f.write_text(
        "import pytest\n\n"
        "def test_emits_warning():\n"
        "    with pytest.warns(UserWarning):\n"
        "        import warnings\n"
        "        warnings.warn('x', UserWarning)\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert not any("no assertions" in i.message for i in out["assertion_issues"])


def test_run_dynamic_validation_uses_json_report_when_plugin_present(
    tmp_path, monkeypatch
):
    """The json-report flag is used and parsed when the plugin is present.

    GIVEN the json-report plugin reports as installed
    WHEN dynamic validation runs the target test file
    THEN pytest is invoked with the --json-report flag
    AND the produced report's pass count is parsed into the result
    """
    qc = _load_script()
    f = tmp_path / "test_x.py"
    f.write_text('"""t."""\ndef test_x():\n    assert True\n')
    c = qc.TestQualityChecker(f)

    monkeypatch.setattr(qc.importlib.util, "find_spec", lambda _name: object())

    captured: dict = {}

    class _Result:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(cmd, **_kwargs):
        captured["cmd"] = cmd
        for arg in cmd:
            if arg.startswith("--json-report-file="):
                with open(arg.split("=", 1)[1], "w") as fh:
                    json.dump(
                        {"summary": {"passed": 3, "failed": 0, "error": 0}},
                        fh,
                    )
        return _Result()

    monkeypatch.setattr(qc.subprocess, "run", fake_run)

    out = c.run_dynamic_validation()

    assert "--json-report" in captured["cmd"]
    assert out["passed"] == 3


# ---- SAN-008: _is_vague_result_assertion helper ----


def test_is_vague_result_assertion_exists():
    """_is_vague_result_assertion must be a callable on TestQualityChecker."""
    qc = _load_script()
    assert callable(getattr(qc.TestQualityChecker, "_is_vague_result_assertion", None))


def test_is_vague_result_assertion_true_for_existence_only(tmp_path):
    """Identifies assertions that only prove something exists.

    Revised from the original 'assert result == 5' case: a comparison
    against a concrete value states an expectation, so it is not vague.
    What is vague is asserting existence and nothing more.
    """
    qc = _load_script()
    c = qc.TestQualityChecker(tmp_path / "t.py")
    for source in ("assert result", "assert result is not None", "assert x != None"):
        node = ast.parse(source).body[0]
        assert c._is_vague_result_assertion(node) is True, source


def test_is_vague_result_assertion_false_for_specific_compare(tmp_path):
    """Does not flag 'assert value.status == ok' as vague."""
    qc = _load_script()
    node = ast.parse("assert response.status == 'ok'").body[0]
    c = qc.TestQualityChecker(tmp_path / "t.py")
    assert c._is_vague_result_assertion(node) is False


def test_is_vague_result_assertion_false_for_a_predicate_call(tmp_path):
    """Does not flag a predicate call whose name already states the check."""
    qc = _load_script()
    node = ast.parse("assert is_valid(payload)").body[0]
    c = qc.TestQualityChecker(tmp_path / "t.py")
    assert c._is_vague_result_assertion(node) is False


def test_is_vague_result_assertion_false_for_a_named_expectation(tmp_path):
    """Does not flag a comparison against a concrete value."""
    qc = _load_script()
    node = ast.parse("assert result == {'id': 'w1'}").body[0]
    c = qc.TestQualityChecker(tmp_path / "t.py")
    assert c._is_vague_result_assertion(node) is False


def test_check_assertion_quality_still_flags_vague_result(tmp_path):
    """Behavior guard: a vague assertion is still reported after refactor.

    The pinned shape changed with TR-001. It was `assert result == 5`,
    which states an expectation and is no longer vague. It is now
    `assert result is not None`, which does not.
    """
    qc = _load_script()
    f = tmp_path / "test_vague.py"
    f.write_text(
        "import x\ndef test_something_returns_correctly():\n"
        "    result = do_thing()\n"
        "    assert result is not None\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("Vague assertion" in i.message for i in out["assertion_issues"])


# ---- SAN-009: _parse_test_report helper ----


def test_parse_test_report_exists():
    """_parse_test_report must be a callable on TestQualityChecker."""
    qc = _load_script()
    assert callable(getattr(qc.TestQualityChecker, "_parse_test_report", None))


def test_parse_test_report_reads_valid_json(tmp_path):
    """Returns parsed summary dict from a valid JSON report file."""
    qc = _load_script()
    report_path = tmp_path / "report.json"
    report_path.write_text(
        json.dumps({"summary": {"passed": 3, "failed": 1, "error": 0, "skipped": 0}})
    )
    c = qc.TestQualityChecker(tmp_path / "t.py")
    result = c._parse_test_report(report_path, fallback_returncode=0)
    assert result["passed"] == 3
    assert result["failures"] == 1


# ---- SAN-010: _run_check_or_validate helper ----


def test_run_check_or_validate_exists():
    """_run_check_or_validate must be a module-level callable."""
    qc = _load_script()
    assert callable(getattr(qc, "_run_check_or_validate", None))


def test_run_check_or_validate_prints_report(monkeypatch, tmp_path, capsys):
    """Behavior guard: the check command prints the human report through the helper."""
    qc = _load_script()
    f = _good_test_file(tmp_path)

    _fake_passing_pytest(monkeypatch, qc)
    args = argparse.Namespace(
        check=str(f), validate=None, output=None, output_json=False, coverage=None
    )
    checker = qc.TestQualityChecker(f)
    qc._run_check_or_validate(checker, args)
    printed = capsys.readouterr().out
    assert "Test Quality Report" in printed, printed


# ---------------------------------------------------------------------------
# SAN-019: cache file content to avoid double-reads
# ---------------------------------------------------------------------------


class TestSAN019FileCaching:
    """TestQualityChecker must read test_path at most once per instance.

    GIVEN a checker whose test file contains valid Python
    WHEN run_static_analysis() and calculate_metrics() are both called
    THEN the underlying file is opened exactly once.
    """

    def test_file_opened_once_across_static_and_metrics(self, tmp_path: Path) -> None:
        qc = _load_script()
        test_file = tmp_path / "test_sample.py"
        test_file.write_text("def test_foo():\n    assert True\n")

        checker = qc.TestQualityChecker(test_file)
        open_calls: list[str] = []
        real_open = open

        def counting_open(path, *args, **kwargs):
            open_calls.append(str(path))
            return real_open(path, *args, **kwargs)

        with patch("builtins.open", side_effect=counting_open):
            checker.run_static_analysis()
            checker.calculate_metrics()

        file_reads = [c for c in open_calls if str(test_file) in c]
        assert len(file_reads) <= 1, (
            f"test_path opened {len(file_reads)} times; expected at most 1"
        )


def test_dynamic_validation_runs_without_python_on_path(tmp_path):
    """Dynamic validation must not depend on `python` being on PATH.

    GIVEN an environment whose PATH resolves no bare `python`
    (Debian/WSL boxes ship only `python3`; simulated with an empty PATH)
    WHEN run_dynamic_validation executes a trivial passing test file
    THEN pytest runs via the interpreter already executing the checker
    (sys.executable) and reports the pass,
    AND no "Test setup failed" error is recorded
    """
    qc = _load_script()
    f = _good_test_file(tmp_path)
    checker = qc.TestQualityChecker(f)
    with patch.dict(qc.os.environ, {"PATH": ""}):
        validation = checker.run_dynamic_validation()

    # On exception paths "errors" is a list of message strings. On a
    # successful run the report parser stores an error *count*.
    errors = validation["errors"]
    setup_failures = (
        [e for e in errors if "Test setup failed" in str(e)]
        if isinstance(errors, list)
        else []
    )
    assert not setup_failures, f"checker depends on PATH python: {setup_failures}"
    assert validation["execution_result"] == 0


# ---------------------- rubric: what the score is allowed to punish ----------


def _many_tests_file(tmp_path: Path, count: int, *, bdd: int = 0) -> Path:
    """Write a file of documented, well-asserted tests, `bdd` of them BDD-style."""
    parts = ['"""Module of behavior tests."""\n', "import pytest\n\n"]
    for i in range(count):
        if i < bdd:
            doc = (
                f'    """Behavior {i}.\n\n'
                "    GIVEN a prepared value\n"
                "    WHEN it is doubled\n"
                "    THEN the result matches the expected product\n"
                '    """\n'
            )
        else:
            doc = f'    """Doubling {i} produces the expected product."""\n'
        parts.append(
            f"def test_behavior_{i}_doubles_its_input():\n{doc}    assert {i} * 2 == {i * 2}\n\n"
        )
    p = tmp_path / "test_many.py"
    p.write_text("".join(parts))
    return p


def test_bdd_check_accepts_given_when_then_without_and(tmp_path):
    """AND is an optional continuation, not a required BDD keyword.

    GIVEN a docstring with GIVEN, WHEN and THEN but no AND
    WHEN the BDD check runs
    THEN the test is treated as compliant
    """
    qc = _load_script()
    f = tmp_path / "test_no_and.py"
    f.write_text(
        '"""Module."""\n'
        "import pytest\n\n"
        "def test_thing_behaves():\n"
        '    """Summary.\n\n'
        "    GIVEN a value\n"
        "    WHEN it is used\n"
        "    THEN the outcome holds\n"
        '    """\n'
        "    assert 1 == 1\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert out["bdd_compliance"] == []


def test_bdd_suggestion_never_asks_for_and(tmp_path):
    """A missing-keyword suggestion names only the required keywords.

    GIVEN a docstring with GIVEN but neither WHEN nor THEN
    WHEN the BDD check runs
    THEN the suggestion asks for WHEN and THEN, and never for AND
    """
    qc = _load_script()
    f = tmp_path / "test_partial.py"
    f.write_text(
        '"""Module."""\n'
        "import pytest\n\n"
        "def test_thing_behaves():\n"
        '    """GIVEN a value only."""\n'
        "    assert 1 == 1\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    suggestions = " ".join(i.suggestion or "" for i in out["bdd_compliance"])
    assert "WHEN" in suggestions
    assert "THEN" in suggestions
    assert "AND" not in suggestions


def test_specific_comparison_is_not_a_vague_assertion(tmp_path):
    """Comparing a value to a concrete expectation is specific, whatever it is named.

    GIVEN an assertion comparing `result` to a literal
    WHEN the assertion check runs
    THEN nothing is flagged, because the expectation is stated
    """
    qc = _load_script()
    f = tmp_path / "test_specific.py"
    f.write_text(
        '"""Module."""\n'
        "import pytest\n\n"
        "def test_lookup_returns_the_stored_row():\n"
        "    result = {'id': 'w1'}\n"
        "    assert result == {'id': 'w1'}\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert out["assertion_issues"] == []


@pytest.mark.parametrize(
    "assertion", ["assert result", "assert result is not None", "assert result != None"]
)
def test_truthiness_and_none_checks_are_vague(tmp_path, assertion):
    """An assertion that only proves something exists is vague.

    GIVEN an assertion that checks truthiness or non-None
    WHEN the assertion check runs
    THEN it is flagged, because no expectation was stated
    """
    qc = _load_script()
    f = tmp_path / "test_truthy.py"
    f.write_text(
        '"""Module."""\n'
        "import pytest\n\n"
        "def test_lookup_returns_something():\n"
        "    result = {'id': 'w1'}\n"
        f"    {assertion}\n"
    )
    checker = qc.TestQualityChecker(f)
    out = checker.run_static_analysis()
    assert any("Vague assertion" in i.message for i in out["assertion_issues"])


def test_terse_docstrings_do_not_floor_the_score(tmp_path):
    """A large, well-asserted suite is not scored as worthless for terse docstrings.

    GIVEN 30 documented tests with specific assertions and no BDD keywords
    WHEN the file is scored
    THEN it lands in the usable range instead of collapsing to zero
    """
    qc = _load_script()
    f = _many_tests_file(tmp_path, 30)
    checker = qc.TestQualityChecker(f)
    results = checker.run_full_validation()
    assert results["quality_score"] >= 70


def test_bdd_penalty_is_proportional_to_the_tests_that_lack_it(tmp_path):
    """Half a suite in BDD style scores between none of it and all of it.

    GIVEN three suites of equal size with 0, half, and full BDD coverage
    WHEN each is scored
    THEN the scores increase with coverage
    """
    qc = _load_script()
    scores = []
    for bdd in (0, 5, 10):
        d = tmp_path / f"bdd{bdd}"
        d.mkdir()
        f = _many_tests_file(d, 10, bdd=bdd)
        scores.append(qc.TestQualityChecker(f).run_full_validation()["quality_score"])
    assert scores[0] < scores[1] < scores[2]


def test_score_breakdown_names_what_each_category_cost(tmp_path):
    """The score explains itself, so a low number can be acted on.

    GIVEN a file with no BDD keywords
    WHEN it is scored
    THEN the result carries a breakdown naming the BDD deduction
    """
    qc = _load_script()
    f = _many_tests_file(tmp_path, 10)
    results = qc.TestQualityChecker(f).run_full_validation()
    breakdown = results["score_breakdown"]
    assert breakdown["bdd_compliance"] > 0
    assert breakdown["structure_issues"] == 0


def test_project_interpreter_prefers_the_project_venv(tmp_path):
    """Tests run under the interpreter configured by their own project.

    GIVEN a test file inside a project that has a .venv
    WHEN the runner resolves an interpreter
    THEN it picks the project's python and runs from the project root
    """
    qc = _load_script()
    project = tmp_path / "plugins" / "widget"
    (project / "tests").mkdir(parents=True)
    (project / "pyproject.toml").write_text("[project]\nname = 'widget'\n")
    venv_python = project / ".venv" / "bin" / "python"
    venv_python.parent.mkdir(parents=True)
    venv_python.write_text("#!/bin/sh\n")
    venv_python.chmod(0o755)
    test_file = project / "tests" / "test_widget.py"
    test_file.write_text("def test_x():\n    assert True\n")

    interpreter, cwd = qc.resolve_project_interpreter(test_file)
    assert interpreter == str(venv_python)
    assert cwd == project


def test_workspace_member_runs_from_its_own_project_with_the_root_venv(tmp_path):
    """A workspace member's tests run under its own pytest settings.

    GIVEN a plugin project with no .venv inside a workspace root that has one
    WHEN the runner resolves an interpreter
    THEN it uses the root's python but runs from the plugin's directory,
    where the plugin's pyproject supplies its pytest configuration
    """
    qc = _load_script()
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'root'\n")
    root_python = tmp_path / ".venv" / "bin" / "python"
    root_python.parent.mkdir(parents=True)
    root_python.write_text("#!/bin/sh\n")
    root_python.chmod(0o755)
    member = tmp_path / "plugins" / "member"
    (member / "tests").mkdir(parents=True)
    (member / "pyproject.toml").write_text("[project]\nname = 'member'\n")
    test_file = member / "tests" / "test_member.py"
    test_file.write_text("def test_x():\n    assert True\n")

    interpreter, cwd = qc.resolve_project_interpreter(test_file)
    assert interpreter == str(root_python)
    assert cwd == member


def test_project_interpreter_falls_back_to_the_running_one(tmp_path):
    """Without a project venv the checker uses the interpreter it runs under.

    GIVEN a test file with no project venv above it
    WHEN the runner resolves an interpreter
    THEN it falls back to the current interpreter
    """
    qc = _load_script()
    test_file = tmp_path / "test_loose.py"
    test_file.write_text("def test_x():\n    assert True\n")
    interpreter, _cwd = qc.resolve_project_interpreter(test_file)
    assert interpreter == sys.executable


def test_dynamic_run_finds_the_test_file_from_the_project_root(tmp_path, monkeypatch):
    """A relative test path still resolves once the run moves to the project root.

    GIVEN a test file addressed relatively from outside its project
    WHEN the dynamic validation runs it from that project's root
    THEN pytest finds the file and reports the run, not a usage error
    """
    qc = _load_script()
    project = tmp_path / "widget"
    (project / "tests").mkdir(parents=True)
    (project / "pyproject.toml").write_text(
        "[project]\nname = 'widget'\nversion = '0'\n"
    )
    (project / "tests" / "test_widget.py").write_text(
        '"""Widget tests."""\n\ndef test_widget_adds():\n    assert 1 + 1 == 2\n'
    )
    monkeypatch.chdir(tmp_path)

    checker = qc.TestQualityChecker(Path("widget/tests/test_widget.py"))
    out = checker.run_dynamic_validation()
    assert out["execution_result"] == 0, out


def test_undocumented_tests_are_charged_to_documentation_not_bdd(tmp_path):
    """A test with no docstring is a documentation problem, charged once.

    GIVEN a file whose tests carry no docstrings at all
    WHEN the file is scored
    THEN the BDD category charges nothing, because there is no docstring
      to hold clauses, and the documentation category and the metrics
      floor carry the cost instead

    Pinned deliberately (TR-001): making the BDD check treat a missing
    docstring as a missing clause would charge the same absence twice.
    """
    qc = _load_script()
    f = tmp_path / "test_undocumented.py"
    f.write_text(
        "import pytest\n\n"
        "def test_widget_adds_two_numbers():\n"
        "    assert 1 + 1 == 2\n\n"
        "def test_widget_subtracts_two_numbers():\n"
        "    assert 3 - 1 == 2\n"
    )
    results = qc.TestQualityChecker(f).run_full_validation()
    assert results["static_analysis"]["bdd_compliance"] == []
    assert results["score_breakdown"]["bdd_compliance"] == 0
    assert results["score_breakdown"]["documentation"] > 0
    assert results["score_breakdown"]["metrics"] > 0


def test_main_coverage_flag_fails_instead_of_printing_help_and_exiting_zero(
    monkeypatch, capsys, tmp_path
):
    """--coverage has no implementation here; a silent exit 0 reads as a pass."""
    qc = _load_script()
    monkeypatch.setattr(
        sys, "argv", ["quality_checker.py", "--coverage", str(tmp_path)]
    )

    with pytest.raises(SystemExit) as excinfo:
        qc.main()

    assert excinfo.value.code == 1
    assert "test_analyzer.py --coverage" in capsys.readouterr().out


# ---------------------- directory targets ----------------------


def _two_file_test_dir(tmp_path: Path) -> Path:
    """Build a tests directory: one clean file, one with a too-short name.

    Both files open with ``from __future__``, which must be the first
    statement of a module, so concatenating them into one source would be a
    SyntaxError. A directory check has to parse each file on its own.
    """
    tests_dir = tmp_path / "tests"
    (tests_dir / "unit").mkdir(parents=True)
    _good_test_file(tests_dir)
    (tests_dir / "unit" / "test_short.py").write_text(
        '"""Short-name fixture."""\n'
        "from __future__ import annotations\n"
        "import pytest\n\n"
        "def test_x():\n"
        "    assert 1 + 1 == 2\n"
    )
    good = tests_dir / "test_good.py"
    good.write_text("from __future__ import annotations\n" + good.read_text())
    return tests_dir


def test_static_analysis_of_a_directory_attributes_issues_to_their_file(tmp_path):
    """--check accepts a directory and says which file each issue is in.

    GIVEN a tests directory holding a nested file with a too-short test name
    WHEN static analysis runs on the directory
    THEN the naming issue is reported against that nested file
    """
    qc = _load_script()
    tests_dir = _two_file_test_dir(tmp_path)

    analysis = qc.TestQualityChecker(tests_dir).run_static_analysis()

    naming = analysis["naming_issues"]
    assert [issue.file for issue in naming] == [
        str(tests_dir / "unit" / "test_short.py")
    ]
    assert analysis["structure_issues"] == []


def test_metrics_of_a_directory_sum_over_every_test_file(tmp_path):
    """Metrics for a directory count the tests in all of its test files.

    GIVEN a directory with two tests in one file and one in a nested file
    WHEN metrics are calculated for the directory
    THEN the test count is three
    """
    qc = _load_script()
    tests_dir = _two_file_test_dir(tmp_path)

    metrics = qc.TestQualityChecker(tests_dir).calculate_metrics()

    assert metrics["test_count"] == 3
    assert metrics["assertion_count"] >= 5


def test_a_syntax_error_in_one_file_does_not_hide_the_others(tmp_path):
    """One unparsable file is reported, and its siblings are still analyzed.

    GIVEN a directory with a broken test file next to a valid one
    WHEN static analysis runs on the directory
    THEN the syntax error names the broken file and the valid file is scored
    """
    qc = _load_script()
    tests_dir = _two_file_test_dir(tmp_path)
    broken = tests_dir / "test_broken.py"
    broken.write_text("def test_broken(:\n")

    checker = qc.TestQualityChecker(tests_dir)
    analysis = checker.run_static_analysis()

    assert [issue.file for issue in analysis["structure_issues"]] == [str(broken)]
    assert len(analysis["naming_issues"]) == 1
    assert checker.calculate_metrics()["test_count"] == 3


def test_a_directory_without_test_files_is_a_structure_error(tmp_path):
    """An empty directory is reported, not scored as a clean suite.

    GIVEN a directory containing no test_*.py files
    WHEN static analysis runs on it
    THEN a structure error says no test files were found
    """
    qc = _load_script()
    empty = tmp_path / "empty"
    empty.mkdir()

    analysis = qc.TestQualityChecker(empty).run_static_analysis()

    messages = [issue.message for issue in analysis["structure_issues"]]
    assert messages == [f"No test files found in {empty}"]


def test_main_check_on_a_directory_emits_a_success_envelope(
    monkeypatch, capsys, tmp_path
):
    """The CLI's --check runs to completion on a tests directory.

    GIVEN a tests directory and a pytest subprocess that passes
    WHEN quality_checker.py --check <dir> --output-json runs
    THEN it prints a success envelope counting every test in the directory
    """
    qc = _load_script()
    tests_dir = _two_file_test_dir(tmp_path)

    def _passing_pytest(cmd, **_kwargs):
        return qc.subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(qc.subprocess, "run", _passing_pytest)
    monkeypatch.setattr(
        sys,
        "argv",
        ["quality_checker.py", "--check", str(tests_dir), "--output-json"],
    )

    qc.main()

    payload = json.loads(capsys.readouterr().out)
    assert payload["success"] is True
    assert payload["data"]["metrics"]["test_count"] == 3


def test_a_test_run_that_times_out_is_not_measured_rather_than_failed(
    monkeypatch, tmp_path
):
    """A suite longer than the run cap is unmeasured, not failing.

    GIVEN a test file whose pytest run exceeds the 30s cap
    WHEN the checker validates and scores it
    THEN the run is reported as not measured, costs no execution points,
    and the recommendation says the score excludes execution
    """
    qc = _load_script()
    f = _good_test_file(tmp_path)

    def _slow_pytest(cmd, **kwargs):
        if "-c" in cmd:  # the json-report probe answers quickly
            return qc.subprocess.CompletedProcess(cmd, 1)
        raise qc.subprocess.TimeoutExpired(cmd, kwargs["timeout"])

    monkeypatch.setattr(qc.subprocess, "run", _slow_pytest)

    results = qc.TestQualityChecker(f).run_full_validation()

    dynamic = results["dynamic_validation"]
    assert dynamic["errors"] == []
    assert dynamic["not_measured"] == "test run exceeded 30s"
    assert results["score_breakdown"]["execution"] == 0
    assert any("not measured" in rec for rec in results["recommendations"])
    assert not any("Fix failing tests" in rec for rec in results["recommendations"])


def test_every_issue_category_names_its_file_only_for_a_directory(tmp_path):
    """Each check attributes its issues to the file it read.

    GIVEN a test file that trips the structure, naming, assertion, BDD and
        documentation checks
    WHEN static analysis runs on its directory and then on the file alone
    THEN every directory-run issue names the file, and no single-file issue does
    """
    qc = _load_script()
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    noisy = tests_dir / "test_noisy.py"
    noisy.write_text('def test_x():\n    """Checks nothing."""\n    pass\n')

    by_directory = qc.TestQualityChecker(tests_dir).run_static_analysis()
    by_file = qc.TestQualityChecker(noisy).run_static_analysis()

    directory_issues = [i for issues in by_directory.values() for i in issues]
    assert {i.category for i in directory_issues} == {
        "structure",
        "naming",
        "assertion",
        "bdd",
        "documentation",
    }
    assert {i.file for i in directory_issues} == {str(noisy)}
    assert {i.file for issues in by_file.values() for i in issues} == {None}


class _BlockPackage(importlib.abc.MetaPathFinder):
    def __init__(self, package: str) -> None:
        self.package = package

    def find_spec(
        self,
        name: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> None:
        if name.split(".", maxsplit=1)[0] == self.package:
            raise ModuleNotFoundError(f"No module named {name!r}")


@pytest.fixture
def block_leyline() -> Iterator[None]:
    """Hide the leyline package, including any copy already imported."""
    saved = {
        n: sys.modules.pop(n) for n in list(sys.modules) if n.split(".")[0] == "leyline"
    }
    blocker = _BlockPackage("leyline")
    sys.meta_path.insert(0, blocker)
    yield
    sys.meta_path.remove(blocker)
    sys.modules.update(saved)


def test_running_quality_checker_without_leyline_exits_naming_it(
    block_leyline: None,
) -> None:
    """A direct run without leyline exits with a message, not a traceback.

    GIVEN the leyline package cannot be imported
    WHEN quality_checker.py is run as a script
    THEN it exits with a message naming leyline.
    """
    with pytest.raises(SystemExit) as exc:
        runpy.run_path(str(SCRIPT_PATH), run_name="__main__")

    assert "requires the leyline plugin" in str(exc.value.code)


def test_importing_quality_checker_without_leyline_raises_import_error(
    block_leyline: None,
) -> None:
    """An importer gets the ImportError to handle itself.

    GIVEN the leyline package cannot be imported
    WHEN quality_checker.py is imported as a module
    THEN ImportError propagates.
    """
    spec = importlib.util.spec_from_file_location("qc_no_leyline", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)

    with pytest.raises(ImportError):
        spec.loader.exec_module(module)


def test_json_output_carries_issues_as_fields(tmp_path, monkeypatch, capsys):
    """
    GIVEN a test file with a test lacking BDD clauses
    WHEN the checker writes JSON
    THEN each issue is an object with severity, line, and message fields
    AND the level is its plain value, so a caller can filter on both
    """
    qc = _load_script()
    test_file = tmp_path / "test_sample.py"
    test_file.write_text(
        'def test_adds_two_numbers_together():\n    """Adds."""\n    assert 1 + 1 == 2\n'
    )
    monkeypatch.setattr(
        qc.TestQualityChecker,
        "run_dynamic_validation",
        lambda self: {
            "execution_result": 0,
            "test_duration": 0.1,
            "failures": 0,
            "errors": 0,
            "skipped": 0,
            "passed": 1,
            "runner": "x",
        },
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["quality_checker.py", "--validate", str(test_file), "--output-json"],
    )
    qc.main()
    data = json.loads(capsys.readouterr().out)["data"]
    issue = data["static_analysis"]["bdd_compliance"][0]
    assert issue["severity"] == "warning"
    assert issue["line_number"] == 1
    assert "missing BDD patterns" in issue["message"]
    assert data["quality_level"] in {"excellent", "good", "fair", "poor"}


def test_pass_count_is_read_from_pytest_summary_without_json_report(tmp_path):
    """
    GIVEN no json-report file and pytest's summary line on stdout
    WHEN the run is parsed
    THEN the counts are the summary's, not a synthetic single pass
    """
    qc = _load_script()
    checker = qc.TestQualityChecker(tmp_path)
    out = checker._parse_test_report(
        None,
        fallback_returncode=0,
        stdout="..................\n18 passed, 2 skipped in 0.31s\n",
    )
    assert out == {"passed": 18, "failures": 0, "errors": 0, "skipped": 2}
    failed = checker._parse_test_report(
        None, fallback_returncode=1, stdout="3 failed, 15 passed, 1 error in 1.02s\n"
    )
    assert failed == {"passed": 15, "failures": 3, "errors": 1, "skipped": 0}


def test_an_uncollectable_run_is_reported_inconclusive(tmp_path, monkeypatch):
    """
    GIVEN pytest exits 5 (no tests collected) with no json report
    WHEN the run is recorded
    THEN dynamic validation carries inconclusive, and a recommendation says so
    """
    qc = _load_script()
    test_file = tmp_path / "test_empty.py"
    test_file.write_text("")

    class _Done:
        returncode = 5
        stdout = "no tests ran in 0.01s\n"
        stderr = ""

    monkeypatch.setattr(qc.subprocess, "run", lambda *a, **k: _Done())
    checker = qc.TestQualityChecker(test_file)
    validation = {"failures": [], "errors": [], "skipped": 0, "passed": 0}
    checker._run_pytest_subprocess(sys.executable, None, None, 0.0, validation)
    assert validation["inconclusive"] is True
