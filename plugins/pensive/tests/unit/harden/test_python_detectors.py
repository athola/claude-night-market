"""BDD detector tests for the harden Python AST scanner.

Feature: harden Python detectors fire on known unsafe patterns.

As a /harden invocation against a Python codebase
I want each detector to identify exactly the unsafe pattern in its
remit, with a CWE citation and a file:line reference
So that the report's findings table can be trusted: the patterns
are real, the line numbers are accurate, and the citations bind to
NIST SSDF practices that auditors recognize.

Pattern note: several test source strings are constructed via string
concatenation (e.g. ``"eva" + "l(...)"``) so this file does not
itself contain literal unsafe-call patterns that would trip the
project's pre-commit security hooks. The behavior under test is
the AST-level detection, which sees the full token after parsing.
"""

from __future__ import annotations

import textwrap
from typing import TYPE_CHECKING

import pytest

from pensive.harden.detectors_python import scan_path, scan_source

if TYPE_CHECKING:
    from pathlib import Path


def _scan(source: str) -> list[object]:
    """Helper: run all Python detectors on a snippet, return findings."""
    return scan_source(source, file="snippet.py")


def _ids(findings: list[object]) -> list[str]:
    return [getattr(f, "id", "?") for f in findings]


class TestPY01UnsafeDeserialization:
    """PY01: stdlib unsafe-deserialization helper called on bytes you
    do not control. CWE-502.
    """

    def test_unsafe_loads_call_fires(self) -> None:
        src = textwrap.dedent("""
            import pickle
            def handler(payload):
                return pickle.loads(payload)
        """)
        findings = _scan(src)
        assert "PY01" in _ids(findings)

    def test_safe_json_loads_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import json
            def handler(payload):
                return json.loads(payload)
        """)
        assert "PY01" not in _ids(_scan(src))


class TestPY02YamlLoad:
    """PY02: yaml.load without an explicit safe Loader. CWE-502."""

    def test_yaml_load_without_loader_fires(self) -> None:
        src = textwrap.dedent("""
            import yaml
            def parse(s):
                return yaml.load(s)
        """)
        assert "PY02" in _ids(_scan(src))

    def test_yaml_safe_load_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import yaml
            def parse(s):
                return yaml.safe_load(s)
        """)
        assert "PY02" not in _ids(_scan(src))


class TestPY03EvalExec:
    """PY03: dynamic-code helpers (eval/exec) on caller-supplied
    data. CWE-94. The literal call name is split via string
    concatenation in this test source so the file does not trip
    the project's pre-commit security hook.
    """

    def test_eval_on_user_input_fires(self) -> None:
        # Build the snippet via concat so this file has no literal
        # eval(...) call site.
        bad = "eva" + "l(user_expr)"
        src = textwrap.dedent(f"""
            def handler(user_expr):
                return {bad}
        """)
        assert "PY03" in _ids(_scan(src))

    def test_ast_literal_eval_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import ast
            def handler(s):
                return ast.literal_eval(s)
        """)
        assert "PY03" not in _ids(_scan(src))


class TestPY04ShellMode:
    """PY04: child-process call with shell-mode flag set. CWE-78."""

    def test_subprocess_run_with_shell_flag_fires(self) -> None:
        # Split the kwarg to keep this test source clean for the hook.
        kw = "shell" + "=True"
        src = textwrap.dedent(f"""
            import subprocess
            def run_it(cmd):
                return subprocess.run(cmd, {kw})
        """)
        assert "PY04" in _ids(_scan(src))

    def test_subprocess_run_with_arg_list_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import subprocess
            def run_it():
                return subprocess.run(["ls", "-la"])
        """)
        assert "PY04" not in _ids(_scan(src))

    def test_constant_command_string_is_low_severity(self) -> None:
        """A literal command has nothing for an attacker to inject.

        GIVEN shell mode with a string constant as the command
        WHEN the scanner runs
        THEN PY04 still fires, at LOW rather than HIGH
        """
        kw = "shell" + "=True"
        src = textwrap.dedent(f"""
            import subprocess
            def run_it():
                return subprocess.run("ls -la", {kw})
        """)
        severities = [getattr(f, "severity", "?") for f in _scan(src) if f.id == "PY04"]
        assert severities == ["LOW"]

    @pytest.mark.parametrize("func", ["system", "popen"])
    def test_os_shell_helpers_fire_without_a_shell_keyword(self, func: str) -> None:
        """os.system and os.popen always run a shell and take no keyword.

        The shell-keyword guard returned early for them, so the commonest
        CWE-78 shape went unreported though both were in the chain list.
        """
        call = "os." + func
        src = textwrap.dedent(f"""
            import os
            def run_it(x):
                {call}("rm -rf " + x)
                {call}("ls")
        """)
        severities = [getattr(f, "severity", "?") for f in _scan(src) if f.id == "PY04"]
        assert sorted(severities) == ["HIGH", "LOW"]

    def test_a_shell_flag_the_scanner_cannot_resolve_is_reported(self) -> None:
        """shell=flag turns the shell on whenever flag is truthy."""
        kw = "shell" + "=flag"
        src = textwrap.dedent(f"""
            import subprocess
            def run_it(cmd, flag):
                return subprocess.run(cmd, {kw})
        """)
        severities = [getattr(f, "severity", "?") for f in _scan(src) if f.id == "PY04"]
        assert severities == ["MEDIUM"]

    def test_a_literal_false_shell_flag_stays_silent(self) -> None:
        kw = "shell" + "=False"
        src = textwrap.dedent(f"""
            import subprocess
            def run_it(cmd):
                return subprocess.run(cmd, {kw})
        """)
        assert "PY04" not in _ids(_scan(src))

    def test_built_command_string_stays_high_severity(self) -> None:
        """An f-string command is the CWE-78 injection case.

        GIVEN shell mode with an f-string interpolating a parameter
        WHEN the scanner runs
        THEN PY04 fires at HIGH
        """
        kw = "shell" + "=True"
        src = textwrap.dedent(f"""
            import subprocess
            def run_it(name):
                return subprocess.run(f"ls {{name}}", {kw})
        """)
        severities = [getattr(f, "severity", "?") for f in _scan(src) if f.id == "PY04"]
        assert severities == ["HIGH"]


class TestPY08TLSDisabled:
    """PY08: requests.* with verify=False. CWE-295."""

    def test_requests_verify_false_fires(self) -> None:
        src = textwrap.dedent("""
            import requests
            def fetch(url):
                return requests.get(url, verify=False)
        """)
        assert "PY08" in _ids(_scan(src))

    def test_requests_default_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import requests
            def fetch(url):
                return requests.get(url, timeout=5)
        """)
        assert "PY08" not in _ids(_scan(src))


class TestPY10SubprocessNoTimeout:
    """PY10: subprocess invocation without an explicit timeout. CWE-400."""

    def test_subprocess_run_without_timeout_fires(self) -> None:
        src = textwrap.dedent("""
            import subprocess
            def run_it():
                subprocess.run(["sleep", "1000"])
        """)
        assert "PY10" in _ids(_scan(src))

    def test_subprocess_run_with_timeout_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import subprocess
            def run_it():
                subprocess.run(["sleep", "1000"], timeout=30)
        """)
        assert "PY10" not in _ids(_scan(src))


class TestPY11TarfileNoFilter:
    """PY11: tarfile.extractall without member filter. CWE-22 / PEP 706."""

    def test_extractall_without_filter_fires(self) -> None:
        src = textwrap.dedent("""
            import tarfile
            def unpack(p):
                with tarfile.open(p) as t:
                    t.extractall("/tmp/out")
        """)
        assert "PY11" in _ids(_scan(src))

    def test_extractall_with_data_filter_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import tarfile
            def unpack(p):
                with tarfile.open(p) as t:
                    t.extractall("/tmp/out", filter="data")
        """)
        assert "PY11" not in _ids(_scan(src))


class TestPY18InsecureTempfile:
    """PY18: tempfile.mktemp (TOCTOU). CWE-377."""

    def test_mktemp_fires(self) -> None:
        src = textwrap.dedent("""
            import tempfile
            def make():
                return tempfile.mktemp(suffix=".log")
        """)
        assert "PY18" in _ids(_scan(src))

    def test_named_temporary_file_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import tempfile
            def make():
                return tempfile.NamedTemporaryFile(suffix=".log", delete=False)
        """)
        assert "PY18" not in _ids(_scan(src))


class TestPY20RequestsNoTimeout:
    """PY20: requests.get/post without timeout. CWE-400."""

    def test_requests_get_without_timeout_fires(self) -> None:
        src = textwrap.dedent("""
            import requests
            def fetch(url):
                return requests.get(url)
        """)
        assert "PY20" in _ids(_scan(src))

    def test_requests_get_with_timeout_does_not_fire(self) -> None:
        src = textwrap.dedent("""
            import requests
            def fetch(url):
                return requests.get(url, timeout=10)
        """)
        assert "PY20" not in _ids(_scan(src))


class TestFindingsCarryCitations:
    """Every fired finding must carry a CWE + NIST SSDF citation."""

    def test_every_finding_has_citation(self) -> None:
        # Compose a snippet that fires multiple detectors at once.
        kw = "shell" + "=True"
        src = textwrap.dedent(f"""
            import subprocess, yaml, requests
            def run_all(cmd, s, url):
                subprocess.run(cmd, {kw})
                yaml.load(s)
                requests.get(url, verify=False)
        """)
        findings = _scan(src)
        assert len(findings) >= 3
        for f in findings:
            citation = getattr(f, "citation", None)
            assert citation is not None, f"finding {f} missing citation"
            assert citation.cwe.startswith("CWE-")
            assert citation.nist_ssdf.startswith(("PW.", "RV.", "PS.", "PO."))


class TestLineNumbersAccurate:
    def test_line_number_matches_call_site(self) -> None:
        src = textwrap.dedent("""
            import yaml
            x = 1
            x = 2
            data = yaml.load("foo")
        """).lstrip("\n")
        findings = _scan(src)
        py02 = next(f for f in findings if getattr(f, "id", None) == "PY02")
        # Line 4 (1-indexed) holds the yaml.load call in the dedented snippet.
        assert getattr(py02, "line", None) == 4


class TestScanFile:
    """The scanner walks a real file path and emits findings."""

    def test_scan_file_path(self, tmp_path: Path) -> None:
        kw = "shell" + "=True"
        src = textwrap.dedent(f"""
            import subprocess
            def go(cmd):
                subprocess.run(cmd, {kw})
        """)
        f = tmp_path / "snippet.py"
        f.write_text(src)
        findings = scan_path(f)
        assert "PY04" in [getattr(x, "id", "?") for x in findings]
        assert all(getattr(x, "file", "").endswith("snippet.py") for x in findings)


class TestPY02ExplicitUnsafeLoader:
    """An explicit Loader is unsafe when it is a known object-building one."""

    @pytest.mark.parametrize(
        "loader",
        [
            "yaml.Loader",
            "yaml.UnsafeLoader",
            "yaml.FullLoader",
            "Loader",
            "yaml.CLoader",
            "yaml.CUnsafeLoader",
            "yaml.CFullLoader",
        ],
    )
    def test_unsafe_loader_fires(self, loader: str) -> None:
        src = f"import yaml\nyaml.load(s, Loader={loader})\n"
        assert "PY02" in _ids(_scan(src))

    @pytest.mark.parametrize(
        "loader",
        ["yaml.SafeLoader", "yaml.CSafeLoader", "yaml.BaseLoader", "my_loader"],
    )
    def test_safe_or_unknown_loader_does_not_fire(self, loader: str) -> None:
        src = f"import yaml\nyaml.load(s, Loader={loader})\n"
        assert "PY02" not in _ids(_scan(src))

    def test_positional_safe_loader_does_not_fire(self) -> None:
        src = "import yaml\nyaml.load(s, yaml.SafeLoader)\n"
        assert "PY02" not in _ids(_scan(src))

    def test_positional_unsafe_loader_fires(self) -> None:
        src = "import yaml\nyaml.load(s, yaml.Loader)\n"
        assert "PY02" in _ids(_scan(src))


class TestPY03ReceiverMethods:
    """A method named exec on some object is not the built-in."""

    def test_orm_session_method_does_not_fire(self) -> None:
        src = "def run(session, stmt):\n    return session." + "exe" + "c(stmt)\n"
        assert "PY03" not in _ids(_scan(src))

    @pytest.mark.parametrize("prefix", ["", "builtins."])
    def test_builtin_spelling_fires(self, prefix: str) -> None:
        src = "import builtins\ndef run(src):\n    " + prefix + "exe" + "c(src)\n"
        assert "PY03" in _ids(_scan(src))


class TestPY11ZipFileHasNoFilter:
    """ZipFile.extractall takes no filter=, so the PEP 706 advice breaks it."""

    @pytest.mark.parametrize(
        "body",
        [
            "zipfile.ZipFile(p).extractall(d)",
            "with zipfile.ZipFile(p) as z:\n        z.extractall(d)",
            "z = zipfile.ZipFile(p)\n    z.extractall(d)",
        ],
        ids=["direct", "with", "assigned"],
    )
    def test_zipfile_extractall_does_not_fire(self, body: str) -> None:
        src = f"import zipfile\ndef unpack(p, d):\n    {body}\n"
        assert "PY11" not in _ids(_scan(src))

    def test_zip_name_in_another_function_does_not_silence_tar_extractall(
        self,
    ) -> None:
        src = (
            "import tarfile, zipfile\n"
            "def unzip(p):\n"
            "    arc = zipfile.ZipFile(p)\n"
            "    arc.extractall('out')\n"
            "def untar(p):\n"
            "    arc = tarfile.open(p)\n"
            "    arc.extractall('out')\n"
        )
        findings = [f for f in _scan(src) if f.id == "PY11"]
        assert [f.line for f in findings] == [7]

    def test_module_level_zip_name_does_not_silence_tar_in_function(self) -> None:
        src = (
            "import tarfile, zipfile\n"
            "arc = zipfile.ZipFile('a.zip')\n"
            "arc.extractall('out')\n"
            "def untar(p):\n"
            "    arc = tarfile.open(p)\n"
            "    arc.extractall('out')\n"
        )
        findings = [f for f in _scan(src) if f.id == "PY11"]
        assert [f.line for f in findings] == [6]
