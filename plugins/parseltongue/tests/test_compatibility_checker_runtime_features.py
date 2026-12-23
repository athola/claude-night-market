"""Runtime features that break Python 3.9 but were reported compatible.

`_has_union_annotation` looked only at annotations, so a runtime
`isinstance(x, int | str)` (the usual hook break on 3.9) passed, as did
aliased `datetime.UTC`, `StrEnum`, `zip(strict=)`, `typing.Self` and PEP 695.
"""

from __future__ import annotations

import sys
import textwrap

import pytest

from parseltongue.analysis import compatibility_checker as checker_module
from parseltongue.analysis.compatibility_checker import CompatibilityChecker


def _min_version(code: str) -> str:
    report = CompatibilityChecker().check_compatibility(
        textwrap.dedent(code), ["3.9", "3.10", "3.11", "3.12"]
    )
    return report["minimum_version"]


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("isinstance(1, int | str)\n", "3.10"),
        ("from __future__ import annotations\nAlias = int | None\n", "3.10"),
        ("issubclass(bool, list[int] | dict)\n", "3.10"),
        ("import datetime as dt\nnow = dt.UTC\n", "3.11"),
        ("from enum import StrEnum\n", "3.11"),
        ("import enum\nclass C(enum.StrEnum):\n    A = 'a'\n", "3.11"),
        ("pairs = list(zip([1], [2], strict=True))\n", "3.10"),
        ("from typing import Self\n", "3.11"),
        ("def first[T](items: list[T]) -> T:\n    return items[0]\n", "3.12"),
        ("type Pair = tuple[int, int]\n", "3.12"),
    ],
)
def test_runtime_feature_raises_minimum_version(code: str, expected: str) -> None:
    assert _min_version(code) == expected


@pytest.mark.parametrize(
    "code",
    ["flags = 1 | 2\n", "MASK = 4\nvalue = 3 | MASK\n", "merged = {1} | {2}\n"],
)
def test_bitwise_or_on_values_stays_compatible(code: str) -> None:
    assert _min_version(code) == "3.0"


def _unparseable_report(
    monkeypatch: pytest.MonkeyPatch, code: str
) -> dict[str, object]:
    """Read ``code`` as a Python 3.10 interpreter that cannot parse it would."""

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise SyntaxError("grammar newer than this interpreter")

    source = textwrap.dedent(code)
    # Scoped to the one call: ast.parse is global, and pytest uses it too.
    with monkeypatch.context() as patch:
        patch.setattr(checker_module.ast, "parse", refuse)
        patch.setattr(checker_module, "_parse_floor", lambda: "3.11")
        return CompatibilityChecker().check_compatibility(
            source, ["3.9", "3.10", "3.11", "3.12"]
        )


@pytest.mark.parametrize(
    "code",
    [
        "def first[T](items: list[T]) -> T:\n    return items[0]\n",
        "class Box[T]:\n    pass\n",
        "async def get[T](x: T) -> T:\n    return x\n",
        "type Pair = tuple[int, int]\n",
        "type Alias[T] = list[T]\n",
    ],
)
def test_pep_695_reads_as_312_when_the_interpreter_cannot_parse_it(
    monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    assert _unparseable_report(monkeypatch, code)["minimum_version"] == "3.12"


def test_unknown_newer_syntax_reports_the_parse_floor(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    report = _unparseable_report(
        monkeypatch, "try:\n    pass\nexcept* ValueError:\n    pass\n"
    )

    assert report["minimum_version"] == "3.11"
    assert report["parse_floor"] == "3.11"
    assert report["compatible_versions"] == []


def test_unparseable_code_never_reports_the_oldest_version() -> None:
    report = CompatibilityChecker().check_compatibility("def (:\n", ["3.9"])

    running = (sys.version_info.major, sys.version_info.minor)
    floor = tuple(int(p) for p in str(report["minimum_version"]).split("."))
    assert floor > running
    assert report["parse_floor"] == report["minimum_version"]
    assert "floor" in str(report["error"])
    assert report["compatible_versions"] == []
