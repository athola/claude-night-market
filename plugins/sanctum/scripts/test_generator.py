#!/usr/bin/env python3
"""Test Generation Tool.

Generates test scaffolding following TDD/BDD principles.
Part of the test-updates skill tooling suite.

Usage:
    python test_generator.py --source /path/to/source.py
    python test_generator.py --module my_package.my_module
    python test_generator.py --source src/x.py --style gherkin --output x.feature

An existing test file is never replaced unless --force is given.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Union

# D-13: pull canonical CLI envelope helpers from leyline.
# The repo keeps plugins side by side, the install cache nests them by
# version: resolve leyline in either, falling back to the repo path.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vendored_leyline_sibling_plugins import (  # noqa: E402 - after sys.path setup
    add_sibling_src_to_path,
)

add_sibling_src_to_path(__file__, "leyline")

try:
    from leyline.cli_envelope import (  # noqa: E402 - import after sys.path setup
        error_envelope,
        success_envelope,
    )
except ImportError:
    # ADR-0001: a direct run says what is missing instead of raising a
    # traceback. An importer gets the ImportError to handle itself.
    if __name__ != "__main__":
        raise
    sys.exit(
        f"{Path(__file__).name}: requires the leyline plugin, which is not installed"
    )


class TestStyle(Enum):
    """BDD test styles."""

    PYTEST_BDD = "pytest_bdd"
    DOCSTRING_BDD = "docstring_bdd"
    GHERKIN = "gherkin"


@dataclass
class TestConfig:
    """Configuration for test generation."""

    style: TestStyle
    output_path: Path | None = None
    include_fixtures: bool = True
    include_edge_cases: bool = True
    include_error_cases: bool = True
    overwrite: bool = False


class TestFileExistsError(FileExistsError):
    """Raised instead of overwriting a test file that already exists."""


#: Parameters bound by the call itself, never given a placeholder value.
_BOUND_PARAMS = frozenset({"self", "cls"})

_FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
_Function = Union[ast.FunctionDef, ast.AsyncFunctionDef]

#: Directories that end the walk up from a source file to its tests/.
_PROJECT_MARKERS = ("pyproject.toml", "setup.py", "setup.cfg", ".git")


def _indent(lines: list[str], depth: int) -> str:
    pad = " " * depth
    return "".join(f"{pad}{line}\n" if line else "\n" for line in lines)


def _placeholder_lines(params: list[str], value: str) -> list[str]:
    """Assign each parameter a placeholder, so the call below it runs."""
    return [
        f"{param} = {value.format(param=param)}  # TODO: real value" for param in params
    ]


def _call(name: str, func: _Function, params: list[str]) -> str:
    """Render a call to *func* as *name*, with keyword-only parameters named."""
    keyword_only = {a.arg for a in func.args.kwonlyargs}
    args = [f"{p}={p}" if p in keyword_only else p for p in params]
    return f"{name}({', '.join(args)})"


def _result_of(func: _Function, call: str) -> str:
    """Render the expression that yields the call's result."""
    return f"asyncio.run({call})" if isinstance(func, ast.AsyncFunctionDef) else call


class TestGenerator:
    """Generates test scaffolding from source code analysis.

    Every style produces a file its runner can load: the pytest styles
    compile and collect, the gherkin style is a ``.feature`` file. The
    bodies are placeholders (``TODO`` marks each one) and are meant to be
    filled in, not run as they are.
    """

    def __init__(self, config: TestConfig) -> None:
        """Initialize the test generator."""
        self.config = config

    def generate_from_source(self, source_path: Path) -> str:
        """Generate test scaffolding from source file."""
        tree = ast.parse(Path(source_path).read_text(encoding="utf-8"))
        module_name = Path(source_path).stem

        body = self._generate_fixtures() if self.config.include_fixtures else ""
        for func in self._extract_functions(tree):
            body += self._generate_function_test(func)
        for cls in self._extract_classes(tree):
            body += self._generate_class_test(cls)
        header = self._generate_test_header(module_name)
        if "asyncio.run(" in body:
            header = header.replace('"""\n\n', '"""\n\nimport asyncio\n\n', 1)
        return header + body

    def _extract_functions(self, tree: ast.AST) -> list[_Function]:
        """Return the module's public top-level functions.

        Only the module body is read: walking the whole tree also returned
        every method and nested helper as if it were importable by name.
        """
        body = getattr(tree, "body", [])
        return [
            node
            for node in body
            if isinstance(node, _FUNCTION_NODES) and not node.name.startswith("_")
        ]

    def _extract_classes(self, tree: ast.AST) -> list[ast.ClassDef]:
        """Return the module's public top-level classes."""
        body = getattr(tree, "body", [])
        return [
            node
            for node in body
            if isinstance(node, ast.ClassDef) and not node.name.startswith("_")
        ]

    def _generate_test_header(self, module_name: str) -> str:
        """Generate test file header."""
        if self.config.style == TestStyle.PYTEST_BDD:
            return (
                f'"""BDD-style tests for the {module_name} module."""\n\n'
                "import pytest\n"
                f"from {module_name} import *  # TODO: import the names under test\n\n"
            )
        if self.config.style == TestStyle.DOCSTRING_BDD:
            return (
                f'"""BDD tests for the {module_name} module."""\n\n'
                f"from {module_name} import *  # TODO: import the names under test\n\n"
            )
        # GHERKIN: a .feature file. Step definitions belong in the
        # project's behave steps/ directory, which this tool does not write.
        return f"Feature: {module_name} functionality\n"

    def _generate_fixtures(self) -> str:
        """Generate common test fixtures."""
        if self.config.style == TestStyle.GHERKIN:
            return "\n  Background:\n    Given a configured context\n"
        if self.config.style == TestStyle.PYTEST_BDD:
            return (
                "\n@pytest.fixture\n"
                "def test_context():\n"
                '    """Common test context fixture."""\n'
                '    return {"setup": True, "data": {}}\n'
            )
        return ""

    def _generate_function_test(self, func: _Function) -> str:
        """Generate test for a function."""
        params = self._extract_function_params(func)
        if self.config.style == TestStyle.PYTEST_BDD:
            return self._generate_pytest_bdd_test(func, params)
        if self.config.style == TestStyle.DOCSTRING_BDD:
            return self._generate_docstring_test(func, params)
        return self._generate_gherkin_scenario(func.name, params)

    def _generate_class_test(self, cls: ast.ClassDef) -> str:
        """Generate test for a class."""
        methods = [
            node
            for node in cls.body
            if isinstance(node, _FUNCTION_NODES) and not node.name.startswith("_")
        ]
        if self.config.style == TestStyle.GHERKIN:
            return "".join(self._generate_method_test(m, cls.name) for m in methods)

        init = next(
            (
                node
                for node in cls.body
                if isinstance(node, ast.FunctionDef) and node.name == "__init__"
            ),
            None,
        )
        init_params = self._extract_function_params(init) if init else []
        construct = _call(cls.name, init, init_params) if init else f"{cls.name}()"

        lines = [f"class Test{cls.name}:", f'    """BDD-style tests for {cls.name}."""']
        if self.config.include_fixtures:
            setup = [
                "",
                "def setup_method(self):",
                '    """Build the instance under test."""',
                *(
                    f"    {line}"
                    for line in _placeholder_lines(init_params, '"{param}"')
                ),
                f"    self.instance = {construct}"
                + ("" if init_params else "  # TODO: constructor arguments"),
            ]
            lines.extend(f"    {line}" if line else "" for line in setup)
        content = "\n\n" + "\n".join(lines) + "\n"
        for method in methods:
            content += "\n" + self._generate_method_test(method, cls.name)
        if not methods and not self.config.include_fixtures:
            content += "\n    pass\n"
        return content

    def _generate_method_test(self, method: _Function, class_name: str) -> str:
        """Generate test for class method, indented for a class body."""
        name = method.name
        params = self._extract_function_params(method)
        call = _call(name, method, params)

        if self.config.style == TestStyle.GHERKIN:
            return (
                f"\n  Scenario: {class_name}.{name} behavior\n"
                f"    Given a configured {class_name.lower()} instance\n"
                f"    When {name} is called\n"
                "    Then the result should be successful\n"
            )

        body = ["", *_placeholder_lines(params, '"{param}"')]
        if self.config.include_fixtures:
            target = "self.instance"
        else:
            body.append(f"instance = {class_name}()  # TODO: constructor arguments")
            target = "instance"
        body.append(f"result = {_result_of(method, f'{target}.{call}')}")
        body.append("assert result is not None  # TODO: assert the expected result")

        lines = [
            f"def test_{name}_behavior(self):",
            f'    """{class_name}.{name} behaves as expected.',
            "",
            f"    GIVEN a configured {class_name.lower()} instance",
            f"    WHEN calling {call}",
            "    THEN it should behave as expected",
            '    """',
            *(f"    {line}" if line else "" for line in body),
        ]
        return _indent(lines, 4)

    def _extract_function_params(self, func: _Function) -> list[str]:
        """Extract the parameter names a caller has to supply."""
        args = func.args
        names = [a.arg for a in (*args.posonlyargs, *args.args, *args.kwonlyargs)]
        return [name for name in names if name not in _BOUND_PARAMS]

    def _bdd_test(
        self,
        case: str,
        func_name: str,
        call: str,
        given_then: tuple[str, str],
        body: list[str],
    ) -> str:
        """Render test_<func>_with_<case>_input with its GIVEN/WHEN/THEN."""
        given, then = given_then
        lines = [
            "",
            "",
            f"def test_{func_name}_with_{case}_input():",
            f'    """{func_name}: {then}.',
            "",
            f"    GIVEN {given}",
            f"    WHEN calling {call}",
            f"    THEN {then}",
            '    """',
            *(f"    {line}" if line else "" for line in body),
        ]
        return _indent(lines, 0)

    def _generate_pytest_bdd_test(self, func: _Function, params: list[str]) -> str:
        """Generate pytest BDD-style tests: valid, edge, and error cases."""
        func_name = func.name
        call = _call(func_name, func, params)
        result = _result_of(func, call)
        valid = self._bdd_test(
            "valid",
            func_name,
            call,
            ("valid input parameters", "it should return the expected result"),
            [
                *_placeholder_lines(params, '"test_{param}"'),
                f"result = {result}",
                "assert result is not None  # TODO: assert the expected result",
            ],
        )
        content = valid
        if self.config.include_edge_cases and params:
            content += self._bdd_test(
                "empty",
                func_name,
                call,
                (
                    "empty input parameters",
                    "it should handle the empty case as documented",
                ),
                [
                    *_placeholder_lines(params, '""'),
                    f"result = {result}",
                    "assert result is not None  # TODO: assert the empty-input result",
                ],
            )
        if self.config.include_error_cases:
            content += self._bdd_test(
                "invalid",
                func_name,
                call,
                ("invalid input parameters", "it should raise a ValueError"),
                [
                    *_placeholder_lines(params, "None"),
                    "with pytest.raises(ValueError):  # TODO: the error it raises",
                    f"    {result}",
                ],
            )
        return content

    def _generate_docstring_test(self, func: _Function, params: list[str]) -> str:
        """Generate docstring BDD-style test."""
        func_name = func.name
        call = _call(func_name, func, params)
        lines = [
            "",
            "",
            f"def test_{func_name}_behavior():",
            f'    """Test {func_name} function behavior.',
            "",
            "    GIVEN valid input parameters",
            f"    WHEN calling {call}",
            "    THEN it should return the expected result",
            '    """',
            *(f"    {line}" for line in _placeholder_lines(params, '"test_{param}"')),
            f"    result = {_result_of(func, call)}",
            "    assert result is not None  # TODO: assert the expected result",
        ]
        return _indent(lines, 0)

    def _generate_gherkin_scenario(self, func_name: str, params: list[str]) -> str:
        """Generate Gherkin scenario."""
        param_desc = " and ".join(params) if params else "required parameters"
        scenario = (
            f"\n  Scenario: {func_name} with valid {param_desc}\n"
            f"    Given a configured context with {param_desc}\n"
            f"    When {func_name} is called\n"
            "    Then the result should be successful\n"
        )
        if self.config.include_error_cases:
            scenario += (
                f"\n  Scenario: {func_name} with invalid {param_desc}\n"
                f"    Given a configured context with invalid {param_desc}\n"
                f"    When {func_name} is called\n"
                "    Then an error should be raised\n"
            )
        return scenario

    def default_output_path(self, source_path: Path) -> Path:
        """Where a generated file goes when no --output is given.

        The project's own tests/ directory, found by walking up from the
        source file and stopping at the project root. Without one, a
        tests/ directory beside the source file.
        """
        source_path = Path(source_path).resolve()
        suffix = ".feature" if self.config.style == TestStyle.GHERKIN else ".py"
        name = f"test_{source_path.stem}{suffix}"
        for directory in source_path.parents:
            if (directory / "tests").is_dir():
                return directory / "tests" / name
            if any((directory / marker).exists() for marker in _PROJECT_MARKERS):
                break
        return source_path.parent / "tests" / name

    def save_test_file(self, test_content: str, source_path: Path) -> Path:
        """Save generated test to appropriate location.

        Refuses to replace an existing file unless the config allows it:
        a regenerated scaffold silently overwrote the tests someone wrote.
        """
        output_path = self.config.output_path or self.default_output_path(source_path)
        if output_path.exists() and not self.config.overwrite:
            raise TestFileExistsError(
                f"{output_path} exists; pass --force to replace it or --output "
                "to write elsewhere"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(test_content, encoding="utf-8")
        return output_path


def _module_source(module_name: str) -> Path | None:
    """Resolve an importable module name to its source file."""
    try:
        spec = importlib.util.find_spec(module_name)
    except (ImportError, ValueError):
        return None
    origin = getattr(spec, "origin", None) if spec else None
    if not origin or not origin.endswith(".py"):
        return None
    return Path(origin)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate test scaffolding")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--source", type=str, help="Source file to generate tests for")
    target.add_argument(
        "--module", type=str, help="Importable module name to generate tests for"
    )
    parser.add_argument("--output", type=str, help="Output test file path")
    parser.add_argument(
        "--style",
        choices=["pytest_bdd", "docstring_bdd", "gherkin"],
        default="pytest_bdd",
        help="Test style to generate",
    )
    parser.add_argument(
        "--force", action="store_true", help="Replace an existing test file"
    )
    parser.add_argument(
        "--no-fixtures", action="store_true", help="Skip fixture generation"
    )
    parser.add_argument(
        "--no-edge-cases", action="store_true", help="Skip empty-input test generation"
    )
    parser.add_argument(
        "--no-error-cases", action="store_true", help="Skip error case generation"
    )
    parser.add_argument(
        "--output-json",
        action="store_true",
        help="Output results as JSON for programmatic use",
    )
    return parser


def main() -> None:
    """CLI entry point. Exits 1 on any error, after reporting it."""
    parser = _build_parser()
    args = parser.parse_args()

    if not (args.source or args.module):
        parser.print_help()
        return

    config = TestConfig(
        style=TestStyle(args.style),
        output_path=Path(args.output) if args.output else None,
        include_fixtures=not args.no_fixtures,
        include_edge_cases=not args.no_edge_cases,
        include_error_cases=not args.no_error_cases,
        overwrite=args.force,
    )
    generator = TestGenerator(config)

    if args.source:
        source_path = Path(args.source)
        if not source_path.exists():
            output_error(f"Source file not found: {source_path}", args)
            raise SystemExit(1)
    else:
        found = _module_source(args.module)
        if found is None:
            output_error(f"Module not found or has no .py source: {args.module}", args)
            raise SystemExit(1)
        source_path = found

    try:
        test_content = generator.generate_from_source(source_path)
        output_path = generator.save_test_file(test_content, source_path)
    except Exception as e:
        output_error(f"Error generating tests: {e}", args)
        raise SystemExit(1) from e

    output_result(
        {
            "test_file": str(output_path),
            "source_file": str(source_path),
            "style": args.style,
            "fixtures_included": config.include_fixtures,
            "edge_cases_included": config.include_edge_cases,
            "error_cases_included": config.include_error_cases,
        },
        args,
    )


def output_result(result: dict, args) -> None:
    """Output result in requested format."""
    if args.output_json:
        print(json.dumps(success_envelope(result), indent=2, default=str))
    else:
        print(f"Generated test file: {result.get('test_file')}")
        print(f"Style: {result.get('style')}")


def output_error(message: str, args) -> None:
    """Output error in requested format."""
    if args.output_json:
        print(json.dumps(error_envelope(message), indent=2))
    else:
        print(f"Error: {message}")


if __name__ == "__main__":
    main()
