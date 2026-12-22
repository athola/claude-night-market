"""Tests for test_generator.py script."""

from __future__ import annotations

import ast as _ast
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).parent.parent / "scripts" / "test_generator.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("sanctum_test_generator", SCRIPT_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["sanctum_test_generator"] = module
    spec.loader.exec_module(module)
    return module


def _function(signature: str) -> _ast.FunctionDef:
    return _ast.parse(f"def {signature}: pass").body[0]


def _make_source(tmp_path: Path) -> Path:
    src = tmp_path / "calculator.py"
    src.write_text(
        "def add(x, y):\n"
        "    return x + y\n"
        "\n"
        "def _hidden():\n"
        "    return 0\n"
        "\n"
        "class Calculator:\n"
        "    def multiply(self, a, b):\n"
        "        return a * b\n"
        "\n"
        "    def _internal(self):\n"
        "        return 1\n"
    )
    return src


def test_test_style_enum_values():
    module = _load_script()
    assert module.TestStyle.PYTEST_BDD.value == "pytest_bdd"
    assert module.TestStyle.DOCSTRING_BDD.value == "docstring_bdd"
    assert module.TestStyle.GHERKIN.value == "gherkin"


def test_test_config_defaults_true():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    assert cfg.include_fixtures
    assert cfg.include_edge_cases
    assert cfg.include_error_cases
    assert cfg.output_path is None


def test_extract_functions_skips_underscored(tmp_path):
    module = _load_script()
    src = _make_source(tmp_path)
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    tree = _ast.parse(src.read_text())
    functions = g._extract_functions(tree)
    names = {f.name for f in functions}
    assert "add" in names
    assert "_hidden" not in names
    # Methods are not importable by name, so they are not module tests.
    assert "multiply" not in names
    assert "_internal" not in names


def test_extract_classes_returns_top_level(tmp_path):
    module = _load_script()
    src = _make_source(tmp_path)
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    tree = _ast.parse(src.read_text())
    classes = g._extract_classes(tree)
    assert any(c.name == "Calculator" for c in classes)


def test_extract_function_params_lists_arg_names():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    func = _ast.parse("def f(a, b, c): pass").body[0]
    assert g._extract_function_params(func) == ["a", "b", "c"]


def test_generate_test_header_pytest_bdd():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    out = g._generate_test_header("calc")
    assert "import pytest" in out
    assert "from calc import *" in out


def test_generate_test_header_docstring_bdd():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.DOCSTRING_BDD)
    g = module.TestGenerator(cfg)
    out = g._generate_test_header("calc")
    assert "BDD" in out
    assert "from calc import *" in out


def test_generate_test_header_gherkin():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.GHERKIN)
    g = module.TestGenerator(cfg)
    out = g._generate_test_header("calc")
    assert out.startswith("Feature: calc")
    assert "import" not in out


def test_generate_fixtures_pytest_bdd_uses_pytest_fixture():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    out = g._generate_fixtures()
    assert "@pytest.fixture" in out


def test_generate_fixtures_gherkin_uses_steps():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.GHERKIN)
    g = module.TestGenerator(cfg)
    out = g._generate_fixtures()
    assert "Background:" in out
    assert "Given a configured context" in out


def test_generate_pytest_bdd_test_includes_error_case():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    out = g._generate_pytest_bdd_test(_function("foo(x)"), ["x"])
    assert "test_foo_with_valid_input" in out
    assert "test_foo_with_invalid_input" in out  # error case included


def test_generate_pytest_bdd_test_omits_error_case_when_disabled():
    module = _load_script()
    cfg = module.TestConfig(
        style=module.TestStyle.PYTEST_BDD, include_error_cases=False
    )
    g = module.TestGenerator(cfg)
    out = g._generate_pytest_bdd_test(_function("foo()"), [])
    assert "test_foo_with_valid_input" in out
    assert "test_foo_with_invalid_input" not in out


def test_generate_docstring_test_uses_docstring_format():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.DOCSTRING_BDD)
    g = module.TestGenerator(cfg)
    out = g._generate_docstring_test(_function("baz(a, b)"), ["a", "b"])
    assert "def test_baz_behavior" in out
    assert "GIVEN" in out
    assert "WHEN calling baz(a, b)" in out


def test_generate_gherkin_scenario_phrasing():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.GHERKIN)
    g = module.TestGenerator(cfg)
    out = g._generate_gherkin_scenario("login", ["user"])
    assert "Scenario: login with valid user" in out


def test_generate_gherkin_scenario_default_when_no_params():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.GHERKIN)
    g = module.TestGenerator(cfg)
    out = g._generate_gherkin_scenario("ping", [])
    assert "required parameters" in out


def test_generate_class_test_emits_setup_method():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    cls = _ast.parse(
        "class Foo:\n    def bar(self): pass\n    def _hidden(self): pass\n"
    ).body[0]
    out = g._generate_class_test(cls)
    assert "class TestFoo" in out
    assert "self.instance = Foo()" in out
    assert "test_bar_behavior" in out


def test_generate_method_test_pytest_bdd():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    method = _ast.parse("def bar(self): pass").body[0]
    out = g._generate_method_test(method, "Foo")
    assert "test_bar_behavior" in out
    assert "self.instance.bar()" in out


def test_generate_method_test_docstring_bdd():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.DOCSTRING_BDD)
    g = module.TestGenerator(cfg)
    method = _ast.parse("def bar(self): pass").body[0]
    out = g._generate_method_test(method, "Foo")
    assert "test_bar_behavior" in out
    assert "GIVEN" in out


def test_generate_method_test_gherkin_placeholder():
    module = _load_script()
    cfg = module.TestConfig(style=module.TestStyle.GHERKIN)
    g = module.TestGenerator(cfg)
    method = _ast.parse("def bar(self): pass").body[0]
    out = g._generate_method_test(method, "Foo")
    assert "Scenario:" in out


def test_generate_from_source_end_to_end(tmp_path):
    module = _load_script()
    src = _make_source(tmp_path)
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    out = g.generate_from_source(src)
    # Top-level function `add` produces a valid-input test
    assert "test_add_with_valid_input" in out
    assert "TestCalculator" in out


def test_save_test_file_writes_to_default_location(tmp_path):
    module = _load_script()
    src = _make_source(tmp_path)
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD)
    g = module.TestGenerator(cfg)
    out_path = g.save_test_file("# generated\n", src)
    assert out_path.exists()
    assert out_path.name == "test_calculator.py"
    assert out_path.parent.name == "tests"


def test_save_test_file_honors_explicit_output_path(tmp_path):
    module = _load_script()
    src = _make_source(tmp_path)
    out_target = tmp_path / "custom_output.py"
    cfg = module.TestConfig(style=module.TestStyle.PYTEST_BDD, output_path=out_target)
    g = module.TestGenerator(cfg)
    out_path = g.save_test_file("# generated\n", src)
    assert out_path == out_target
    assert out_target.read_text() == "# generated\n"


def test_main_no_args_prints_help(monkeypatch, capsys):
    module = _load_script()
    monkeypatch.setattr(sys, "argv", ["test_generator.py"])
    module.main()
    out = capsys.readouterr().out
    assert "Generate test scaffolding" in out


def test_main_source_human_output(tmp_path, monkeypatch, capsys):
    module = _load_script()
    src = _make_source(tmp_path)
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_generator.py", "--source", str(src)],
    )
    module.main()
    out = capsys.readouterr().out
    assert "Generated test file" in out
    assert "Style: pytest_bdd" in out


def test_main_source_json_output(tmp_path, monkeypatch, capsys):
    module = _load_script()
    src = _make_source(tmp_path)
    output = tmp_path / "out.py"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test_generator.py",
            "--source",
            str(src),
            "--output",
            str(output),
            "--style",
            "docstring_bdd",
            "--no-fixtures",
            "--no-edge-cases",
            "--no-error-cases",
            "--output-json",
        ],
    )
    module.main()
    payload = json.loads(capsys.readouterr().out)
    assert payload.get("success") is True
    assert payload["data"]["fixtures_included"] is False
    assert payload["data"]["edge_cases_included"] is False
    assert payload["data"]["error_cases_included"] is False


def test_main_source_missing_human_output(tmp_path, monkeypatch, capsys):
    module = _load_script()
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_generator.py", "--source", str(tmp_path / "missing.py")],
    )
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "Source file not found" in out


def test_main_source_missing_json_output(tmp_path, monkeypatch, capsys):
    module = _load_script()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "test_generator.py",
            "--source",
            str(tmp_path / "missing.py"),
            "--output-json",
        ],
    )
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload.get("success") is False
    assert "not found" in (payload.get("error", "") or json.dumps(payload))


def test_main_module_resolves_an_importable_name(tmp_path, monkeypatch, capsys):
    """
    GIVEN an importable module name
    WHEN main runs with --module
    THEN tests are generated from that module's source file
    """
    module = _load_script()
    src = _make_source(tmp_path)
    monkeypatch.syspath_prepend(str(tmp_path))
    output = tmp_path / "out" / "test_calc.py"
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_generator.py", "--module", src.stem, "--output", str(output)],
    )
    module.main()
    assert "def test_add_with_valid_input" in output.read_text()
    assert "Generated test file" in capsys.readouterr().out


def test_main_module_unknown_exits_nonzero(monkeypatch, capsys):
    module = _load_script()
    monkeypatch.setattr(
        sys, "argv", ["test_generator.py", "--module", "no_such_module_xyz"]
    )
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 1
    assert "Module not found" in capsys.readouterr().out


def test_main_handles_internal_exception(tmp_path, monkeypatch, capsys):
    module = _load_script()
    src = _make_source(tmp_path)

    def _boom(self, source_path):  # noqa: ARG001 - test stub matches mocked interface
        raise RuntimeError("kaboom")

    monkeypatch.setattr(module.TestGenerator, "generate_from_source", _boom)
    monkeypatch.setattr(
        sys,
        "argv",
        ["test_generator.py", "--source", str(src)],
    )
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "kaboom" in out


@pytest.mark.parametrize("style", ["PYTEST_BDD", "DOCSTRING_BDD"])
def test_generated_python_compiles_and_collects(tmp_path, style):
    """
    GIVEN a module with functions, a class, and private helpers
    WHEN scaffolding is generated in a Python style
    THEN the file compiles and pytest collects every generated test

    The generator once emitted setup lines indented inside a top-level
    function and a fixture returning a set holding a dict, so every file
    it wrote failed to import.
    """
    module = _load_script()
    src = _make_source(tmp_path)
    g = module.TestGenerator(module.TestConfig(style=getattr(module.TestStyle, style)))
    out = g.generate_from_source(src)
    compile(out, "generated.py", "exec")
    test_file = tmp_path / "test_generated.py"
    test_file.write_text(out)
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "-p",
            "no:cacheprovider",
            "--no-cov",
            "-c",
            "/dev/null",
            str(test_file),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"PYTHONPATH": str(tmp_path), "PATH": "/usr/bin:/bin"},
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "test_add_with_valid_input" in out or "test_add_behavior" in out
    assert "TestCalculator" in result.stdout


def test_pytest_style_emits_edge_case_only_when_enabled():
    module = _load_script()
    on = module.TestGenerator(module.TestConfig(style=module.TestStyle.PYTEST_BDD))
    off = module.TestGenerator(
        module.TestConfig(style=module.TestStyle.PYTEST_BDD, include_edge_cases=False)
    )
    assert "test_foo_with_empty_input" in on._generate_pytest_bdd_test(
        _function("foo(x)"), ["x"]
    )
    assert "test_foo_with_empty_input" not in off._generate_pytest_bdd_test(
        _function("foo(x)"), ["x"]
    )


def test_gherkin_output_is_a_feature_file(tmp_path):
    """
    GIVEN the gherkin style
    WHEN scaffolding is generated and saved by default
    THEN it is a .feature file holding scenarios, with no Python in it
    """
    module = _load_script()
    src = _make_source(tmp_path)
    g = module.TestGenerator(module.TestConfig(style=module.TestStyle.GHERKIN))
    out = g.generate_from_source(src)
    assert out.startswith("Feature: calculator")
    assert "Scenario: Calculator.multiply behavior" in out
    assert "def " not in out
    assert g.save_test_file(out, src).suffix == ".feature"


def test_save_refuses_to_overwrite_unless_forced(tmp_path):
    """
    GIVEN a test file that already exists
    WHEN scaffolding is saved over it
    THEN it is refused, and replaced only when overwrite is set
    """
    module = _load_script()
    src = _make_source(tmp_path)
    target = tmp_path / "tests" / "test_calculator.py"
    target.parent.mkdir()
    target.write_text("# written by hand\n")
    g = module.TestGenerator(module.TestConfig(style=module.TestStyle.PYTEST_BDD))
    with pytest.raises(module.TestFileExistsError):
        g.save_test_file("# generated\n", src)
    assert target.read_text() == "# written by hand\n"
    forced = module.TestGenerator(
        module.TestConfig(style=module.TestStyle.PYTEST_BDD, overwrite=True)
    )
    forced.save_test_file("# generated\n", src)
    assert target.read_text() == "# generated\n"


def test_default_output_uses_the_project_tests_dir(tmp_path):
    """
    GIVEN src/pkg/mod.py in a project whose tests live in tests/
    WHEN no --output is given
    THEN the scaffold goes to the project's tests/, not src/pkg/tests/
    """
    module = _load_script()
    (tmp_path / "pyproject.toml").write_text("")
    (tmp_path / "tests").mkdir()
    src = tmp_path / "src" / "pkg" / "mod.py"
    src.parent.mkdir(parents=True)
    src.write_text("def f(a):\n    return a\n")
    g = module.TestGenerator(module.TestConfig(style=module.TestStyle.PYTEST_BDD))
    assert g.default_output_path(src) == (tmp_path / "tests" / "test_mod.py").resolve()


_SIGNATURES = """
async def fetch(url, *, retries=3):
    return url, retries


def load(path, /, mode="r", *, strict=False):
    return path, mode, strict


class Client:
    def __init__(self, host, *, port):
        self.host = host

    def get(self, key, *, default=None):
        return key, default

    async def ping(self, *, timeout=1):
        return timeout
"""


@pytest.mark.parametrize("style", ["PYTEST_BDD", "DOCSTRING_BDD"])
def test_generated_calls_run_for_keyword_only_and_async(tmp_path, style):
    """
    GIVEN functions and methods with keyword-only parameters, some async
    WHEN scaffolding is generated and run
    THEN every call binds, and each coroutine runs to a result
    """
    module = _load_script()
    (tmp_path / "client.py").write_text(_SIGNATURES)
    config = module.TestConfig(
        style=getattr(module.TestStyle, style), include_error_cases=False
    )
    out = module.TestGenerator(config).generate_from_source(tmp_path / "client.py")
    test_file = tmp_path / "test_generated.py"
    test_file.write_text(out)

    result = subprocess.run(
        [
            sys.executable,
            "-W",
            "error",
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "--no-cov",
            "-c",
            "/dev/null",
            str(test_file),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env={"PYTHONPATH": str(tmp_path), "PATH": "/usr/bin:/bin"},
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "load(path, mode, strict=strict)" in out
    assert "asyncio.run(fetch(url, retries=retries))" in out
    assert "asyncio.run(self.instance.ping(timeout=timeout))" in out
