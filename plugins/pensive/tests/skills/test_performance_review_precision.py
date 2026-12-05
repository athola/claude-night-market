"""Precision cases for the Tier 1 scan, from the 2026-11-25 full-repo run.

Each scenario is a receiver or call shape the scan reported on this
repository's own source although the code cannot be slow in the way the
finding says: a membership test against a set or dict, or a method that
delegates to a module function of the same name.
"""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import Mock

import pytest

from pensive.skills.performance_review import PerformanceReviewSkill

if TYPE_CHECKING:
    from pathlib import Path


def _membership_findings(code: str, file_path: str = "module.py") -> list[str]:
    context = Mock()
    context.get_file_content.return_value = code
    result = PerformanceReviewSkill().analyze(context, file_path)
    return [f.message for f in result.issues if f.message.startswith("Membership")]


def _recursion_findings(code: str) -> list[str]:
    context = Mock()
    context.get_file_content.return_value = code
    result = PerformanceReviewSkill().analyze(context, "module.py")
    return [f.message for f in result.issues if f.message.startswith("Recursive")]


@pytest.mark.unit
@pytest.mark.parametrize(
    "annotation",
    ["set[str]", "frozenset[str]", "dict[str, int]", "Mapping[str, int]", "Set[str]"],
)
def test_membership_against_a_param_annotated_as_hashed_is_not_reported(
    annotation: str,
) -> None:
    code = (
        f"def pick(names: list[str], seen: {annotation}) -> list[str]:\n"
        "    out = []\n"
        "    for name in names:\n"
        "        if name in seen:\n"
        "            out.append(name)\n"
        "    return out\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
def test_membership_against_an_annotated_local_set_is_not_reported() -> None:
    code = (
        "def pick(names, load):\n"
        "    seen: set[str] = load()\n"
        "    return [n for n in names if n in seen]\n"
        "def walk(names, load):\n"
        "    seen: set[str] = load()\n"
        "    for n in names:\n"
        "        if n in seen:\n"
        "            yield n\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "binding",
    [
        "allowed = base | extra",
        "allowed = base - removed",
        "allowed = base & extra",
        "allowed = loaded or {}",
        "allowed = loaded or frozenset()",
        "allowed = mapping.get(key, set())",
    ],
)
def test_membership_against_set_algebra_or_an_empty_hashed_fallback_is_not_reported(
    binding: str,
) -> None:
    code = (
        "def pick(names, base, extra, removed, loaded, mapping, key):\n"
        f"    {binding}\n"
        "    for name in names:\n"
        "        if name in allowed:\n"
        "            yield name\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
@pytest.mark.parametrize("other_binding", ["remaining = x - y", "remaining = {1}"])
def test_a_name_bound_to_a_list_elsewhere_is_still_reported(other_binding: str) -> None:
    """Names are classified module-wide, so a set or int bound in one
    function must not hide a real list scan under the same name in another.
    """
    code = (
        "def a(x, y):\n"
        f"    {other_binding}\n"
        "def b(items, wanted):\n"
        "    remaining = []\n"
        "    for w in wanted:\n"
        "        if w in remaining:\n"
        "            pass\n"
    )
    assert len(_membership_findings(code)) == 1


@pytest.mark.unit
def test_membership_against_a_list_fallback_is_still_reported() -> None:
    code = (
        "def pick(names, loaded):\n"
        "    allowed = loaded or []\n"
        "    for name in names:\n"
        "        if name in allowed:\n"
        "            yield name\n"
    )
    assert len(_membership_findings(code)) == 1


@pytest.mark.unit
def test_membership_against_a_set_imported_from_a_sibling_module_is_not_reported(
    tmp_path: Path,
) -> None:
    (tmp_path / "models.py").write_text(
        'EXCLUDED: set[str] = {".git", "node_modules"}\n'
        'SKIP = frozenset({"build"})\n'
        'ORDERED = [".git", "dist"]\n',
        encoding="utf-8",
    )
    code = (
        "from .models import EXCLUDED, ORDERED\n"
        "from models import SKIP\n"
        "def scan(entries):\n"
        "    for entry in entries:\n"
        "        if entry in EXCLUDED or entry in SKIP:\n"
        "            continue\n"
        "        if entry in ORDERED:\n"
        "            yield entry\n"
    )
    found = _membership_findings(code, str(tmp_path / "scanner.py"))
    assert len(found) == 1
    assert "in ORDERED" in found[0]


@pytest.mark.unit
def test_a_method_delegating_to_a_same_named_function_is_not_recursion() -> None:
    code = (
        "def load_session(store, key):\n"
        "    return store[key]\n"
        "class Orchestrator:\n"
        "    def load_session(self, key):\n"
        "        return load_session(self.store, key)\n"
        "    @staticmethod\n"
        "    def list_sessions(store):\n"
        "        return list_sessions(store)\n"
    )
    assert _recursion_findings(code) == []


@pytest.mark.unit
def test_a_function_nested_in_a_method_that_calls_itself_is_still_recursion() -> None:
    code = (
        "class Walker:\n"
        "    def run(self, node):\n"
        "        def visit(n):\n"
        "            for child in n.children:\n"
        "                visit(child)\n"
        "        visit(node)\n"
    )
    assert len(_recursion_findings(code)) == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    "binding",
    [
        "allowed = given if given is not None else DEFAULTS",
        "allowed = data.get('weights', {}) if isinstance(data, dict) else None",
        "rows, allowed, total = [], set(), 0",
        "allowed = load_table(text)",
    ],
)
def test_membership_against_a_conditional_unpacked_or_typed_return_is_not_reported(
    binding: str,
) -> None:
    code = (
        "DEFAULTS: frozenset[str] = frozenset({'a'})\n"
        "def load_table(text: str) -> dict[str, int]:\n"
        "    return {}\n"
        "def pick(names, given: set[str] | None, data, text):\n"
        f"    {binding}\n"
        "    for name in names:\n"
        "        if name in allowed:\n"
        "            yield name\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "binding",
    [
        "allowed = given if given is not None else []",
        "rows, allowed = set(), []",
        "allowed = load_rows(text)",
    ],
)
def test_membership_against_a_possible_list_is_still_reported(binding: str) -> None:
    code = (
        "def load_rows(text: str) -> list[str]:\n"
        "    return []\n"
        "def pick(names, given: set[str] | None, text):\n"
        f"    {binding}\n"
        "    for name in names:\n"
        "        if name in allowed:\n"
        "            yield name\n"
    )
    assert len(_membership_findings(code)) == 1


def _recompile_findings(code: str) -> list[str]:
    context = Mock()
    context.get_file_content.return_value = code
    result = PerformanceReviewSkill().analyze(context, "module.py")
    return [f.message for f in result.issues if f.message.startswith("re.compile")]


@pytest.mark.unit
@pytest.mark.parametrize(
    "body",
    [
        "rules.append(re.compile(re.escape(word)))",
        "escaped = re.escape(word)\n        rules.append(re.compile(escaped))",
        "rules.append(re.compile(rf'\\b{word}\\b', re.I))",
    ],
)
def test_a_pattern_built_from_the_loop_variable_is_not_reported(body: str) -> None:
    code = (
        "import re\n"
        "def build(words):\n"
        "    rules = []\n"
        "    for word in words:\n"
        f"        {body}\n"
        "    return rules\n"
    )
    assert _recompile_findings(code) == []


@pytest.mark.unit
def test_a_fixed_pattern_compiled_inside_a_loop_is_still_reported() -> None:
    code = (
        "import re\n"
        "def count(lines, flags):\n"
        "    total = 0\n"
        "    for line in lines:\n"
        "        total += bool(re.compile(r'\\bTODO\\b', flags).search(line))\n"
        "    return total\n"
    )
    assert len(_recompile_findings(code)) == 1


def _space_findings(code: str) -> list[str]:
    context = Mock()
    context.get_file_content.return_value = code
    result = PerformanceReviewSkill().analyze(context, "module.py")
    return [f.message for f in result.issues if f.category == "space"]


@pytest.mark.unit
def test_appending_while_walking_a_nested_structure_is_not_reported() -> None:
    code = (
        "def render(self, sections):\n"
        "    for section in sections:\n"
        "        for finding in section.findings:\n"
        "            self.lines.append(finding.title)\n"
        "        children = section.children\n"
        "        for child in children:\n"
        "            self.lines.append(child)\n"
    )
    assert _space_findings(code) == []


@pytest.mark.unit
def test_appending_across_two_independent_collections_is_still_reported() -> None:
    code = (
        "def pairs(self, left, right):\n"
        "    for a in left:\n"
        "        for b in right:\n"
        "            self.out.append((a, b))\n"
    )
    assert len(_space_findings(code)) == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    "loop",
    [
        "for directory in [cwd] + list(cwd.parents):",
        "for key in list(headers):",
        "for path, digest in list(digests.items())[:100]:",
    ],
)
def test_a_copy_in_the_loop_iterable_is_made_once_and_not_reported(loop: str) -> None:
    code = f"def walk(cwd, headers, digests):\n    {loop}\n        print(cwd)\n"
    assert _space_findings(code) == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "body",
    [
        "out.append(issue.copy())",
        "out.append(dict(issue))",
        "row = table[issue]\n        out.append(row.copy())",
    ],
)
def test_copying_the_item_of_the_current_pass_is_not_reported(body: str) -> None:
    code = (
        "def snapshot(issues, table):\n"
        "    out = []\n"
        "    for issue in issues:\n"
        f"        {body}\n"
        "    return out\n"
    )
    assert _space_findings(code) == []


@pytest.mark.unit
def test_copying_a_loop_invariant_value_each_pass_is_still_reported() -> None:
    code = (
        "def snapshot(issues, base):\n"
        "    out = []\n"
        "    for issue in issues:\n"
        "        merged = base.copy()\n"
        "        merged['id'] = issue\n"
        "        out.append(merged)\n"
        "    return out\n"
    )
    assert len(_space_findings(code)) == 1


# Receiver shapes the branch added classification for, each pinned by the
# one finding that changes when the classification is lost.


@pytest.mark.unit
@pytest.mark.parametrize(
    "annotation", ['"set[str]"', "Optional[set[str]]", '"Optional[frozenset[str]]"']
)
def test_a_quoted_or_optional_hashed_annotation_is_not_reported(
    annotation: str,
) -> None:
    """GIVEN a param annotated as a set through a forward reference or Optional
    WHEN its membership is tested inside a loop
    THEN nothing is reported, as for the bare annotation
    """
    code = (
        f"def pick(names, seen: {annotation}):\n"
        "    out = []\n"
        "    for name in names:\n"
        "        if name in seen:\n"
        "            out.append(name)\n"
        "    return out\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
@pytest.mark.parametrize("annotation", ['"list[str]"', '"not ( valid"', "..."])
def test_a_quoted_list_or_unparsable_annotation_is_still_reported(
    annotation: str,
) -> None:
    """GIVEN a forward reference that names a list, or does not parse
    WHEN its membership is tested inside a loop
    THEN the finding stands: only a hashed container lifts it
    """
    code = (
        f"def pick(names, seen: {annotation}):\n"
        "    out = []\n"
        "    for name in names:\n"
        "        if name in seen:\n"
        "            out.append(name)\n"
        "    return out\n"
    )
    assert len(_membership_findings(code)) == 1


@pytest.mark.unit
def test_substring_tests_against_an_f_string_are_not_reported() -> None:
    """GIVEN a local built from an f-string
    WHEN `x in label` runs inside a loop
    THEN it is a substring test, not list membership, and is not reported
    """
    code = (
        "def tag(parts, a, b):\n"
        "    label = f'{a}-{b}'\n"
        "    for p in parts:\n"
        "        if p in label:\n"
        "            yield p\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
def test_substring_tests_against_each_split_line_are_not_reported() -> None:
    """GIVEN a loop over text.splitlines()
    WHEN each line is searched with `in`
    THEN the loop variable is a string and nothing is reported
    """
    code = (
        "def todos(text, needles):\n"
        "    for line in text.splitlines():\n"
        "        for n in needles:\n"
        "            if n in line:\n"
        "                yield line\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
def test_an_annotated_local_assigned_a_set_is_not_reported() -> None:
    """GIVEN `seen: Collection[str] = set(names)`, whose annotation is not hashed
    WHEN its membership is tested inside a loop
    THEN the assigned set decides it, and nothing is reported
    """
    code = (
        "def pick(names, wanted):\n"
        "    seen: Collection[str] = {n for n in names}\n"
        "    for w in wanted:\n"
        "        if w in seen:\n"
        "            yield w\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
def test_membership_inside_an_async_for_loop_is_reported() -> None:
    """GIVEN `async for` over a stream with a list membership test inside
    WHEN the module is scanned
    THEN it is reported like the same test inside a plain `for`
    """
    code = (
        "async def pick(stream, allowed):\n"
        "    async for item in stream:\n"
        "        if item in allowed:\n"
        "            yield item\n"
    )
    assert len(_membership_findings(code)) == 1


@pytest.mark.unit
def test_a_for_else_block_inside_an_outer_loop_is_still_scanned() -> None:
    """GIVEN an inner `for ... else` whose else block tests list membership
    WHEN it sits inside an outer loop
    THEN the else block is scanned, and the test is reported
    """
    code = (
        "def pick(groups, allowed):\n"
        "    for group in groups:\n"
        "        for item in group:\n"
        "            break\n"
        "        else:\n"
        "            if group in allowed:\n"
        "                yield group\n"
    )
    assert len(_membership_findings(code)) == 1


@pytest.mark.unit
def test_a_set_imported_two_packages_up_is_followed(tmp_path: Path) -> None:
    """GIVEN `from ..consts import NAMES`, where consts binds NAMES to a set
    WHEN membership in NAMES is tested inside a loop
    THEN the import is followed up two levels and nothing is reported
    """
    (tmp_path / "pkg" / "sub").mkdir(parents=True)
    (tmp_path / "pkg" / "consts.py").write_text("NAMES = {'a', 'b'}\n")
    module = tmp_path / "pkg" / "sub" / "mod.py"
    code = (
        "from ..consts import NAMES\n"
        "def pick(items):\n"
        "    for i in items:\n"
        "        if i in NAMES:\n"
        "            yield i\n"
    )
    module.write_text(code)
    assert _membership_findings(code, str(module)) == []


@pytest.mark.unit
def test_a_bare_relative_import_is_not_followed(tmp_path: Path) -> None:
    """GIVEN `from . import consts`, which names no module to read
    WHEN membership in a name from it is tested inside a loop
    THEN the scan does not guess, and the finding stands
    """
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "consts.py").write_text("NAMES = {'a'}\n")
    module = tmp_path / "pkg" / "mod.py"
    code = (
        "from . import NAMES\n"
        "def pick(items):\n"
        "    for i in items:\n"
        "        if i in NAMES:\n"
        "            yield i\n"
    )
    module.write_text(code)
    assert len(_membership_findings(code, str(module))) == 1


@pytest.mark.unit
def test_a_name_bound_before_the_annotated_set_it_copies_is_not_reported() -> None:
    """GIVEN `ALIAS = SEEN` written above `SEEN: Collection[str] = {...}`
    WHEN membership in ALIAS is tested inside a loop
    THEN a second classification pass carries the set to ALIAS
    """
    code = (
        "ALIAS = SEEN\n"
        "SEEN: Collection[str] = {'a', 'b'}\n"
        "def pick(wanted):\n"
        "    for w in wanted:\n"
        "        if w in ALIAS:\n"
        "            yield w\n"
    )
    assert _membership_findings(code) == []


def test_a_set_param_in_one_function_does_not_hide_a_list_in_another() -> None:
    """GIVEN one function takes ``names: set[str]`` and another builds a
    list called ``names``
    WHEN the second tests membership against it inside a loop
    THEN that list scan is reported, because the annotation covers only its
    own function
    """
    code = (
        "def a(names: set[str]) -> bool:\n"
        "    return 'x' in names\n"
        "\n"
        "def b(rows, wanted):\n"
        "    names = [r.name for r in rows]\n"
        "    for w in wanted:\n"
        "        if w in names:\n"
        "            pass\n"
    )

    assert len(_membership_findings(code)) == 1


def test_a_set_param_still_covers_a_closure_inside_its_function() -> None:
    """GIVEN a function annotated ``seen: set[str]`` with a nested helper
    WHEN the helper tests membership against ``seen`` in a loop
    THEN it is not reported, since the helper reads the outer argument
    """
    code = (
        "def outer(items, seen: set[str]):\n"
        "    def inner():\n"
        "        for x in items:\n"
        "            if x in seen:\n"
        "                pass\n"
        "    inner()\n"
    )

    assert _membership_findings(code) == []


@pytest.mark.unit
def test_a_module_set_is_not_undone_by_a_local_list_of_the_same_name() -> None:
    """A module constant is visible in every function; a local list in
    another function shadows it only there.
    """
    code = (
        "S = {1, 2}\n"
        "def a(xs):\n"
        "    for x in xs:\n"
        "        if x in S:\n"
        "            pass\n"
        "def b(r):\n"
        "    S = list(r)\n"
    )
    assert _membership_findings(code) == []


@pytest.mark.unit
@pytest.mark.parametrize(
    "code",
    [
        # A module list stays a list though a function binds a set to it.
        "S = []\ndef g():\n    S = set()\n"
        "def h(xs):\n    for x in xs:\n        if x in S:\n            pass\n",
        # A local list shadows the module set inside its own function.
        "S = {1, 2}\ndef a(xs):\n    S = list(xs)\n"
        "    for x in xs:\n        if x in S:\n            pass\n",
        # A module name rebound to a list is no longer only a set.
        "S = {1}\nS = [1]\ndef h(xs):\n    for x in xs:\n        if x in S:\n            pass\n",
    ],
    ids=["module-list", "local-list-shadow", "module-rebound-to-list"],
)
def test_a_list_binding_that_reaches_the_scan_is_reported(code: str) -> None:
    assert len(_membership_findings(code)) == 1


@pytest.mark.unit
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        # A nested function's list does not shadow its outer function.
        (
            "S = {1}\ndef a(xs):\n    for x in xs:\n        if x in S:\n            pass\n"
            "    def b(ys):\n        S = list(ys)\n",
            0,
        ),
        # A closure reads its outer function's list.
        (
            "def a(xs):\n    S = list(xs)\n    def b():\n"
            "        for x in xs:\n            if x in S:\n                pass\n",
            1,
        ),
        # A module rebinding inside an if is still a module rebinding.
        (
            "S = {1}\nif True:\n    S = [1]\n"
            "def h(xs):\n    for x in xs:\n        if x in S:\n            pass\n",
            1,
        ),
        # A local list turned into a set in the same function is a set.
        (
            "def f(xs):\n    seen = []\n    seen = set(seen)\n"
            "    for x in xs:\n        if x in seen:\n            pass\n",
            0,
        ),
        # An annotated module set is a module constant like an assigned one.
        (
            "S: set[int] = {1}\ndef a(xs):\n    for x in xs:\n        if x in S:\n"
            "            pass\ndef b(r):\n    S = list(r)\n",
            0,
        ),
    ],
    ids=[
        "nested-does-not-shadow-outer",
        "closure-sees-outer-list",
        "module-if-rebind",
        "local-list-then-set",
        "annotated-module-set",
    ],
)
def test_list_bindings_follow_python_scopes(code: str, expected: int) -> None:
    assert len(_membership_findings(code)) == expected
