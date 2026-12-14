"""BDD tests for the rust-review absolute-paths dimension.

Feature: Rust Review Suggests Importing Absolutely Qualified Paths
  As a Rust code reviewer
  I want the skill to flag items reached through a crate-rooted path of
    three or more segments in a function body
  So that authors move the path into a `use` declaration at the head of
    the file, where readers look for a module's dependencies.

Research basis: clippy::absolute_paths (restriction group), checked
against clippy 0.1.97 on 2026-12-04. It flags `crate::a::b`,
`std::a::b`, `core::a::b` and `::std::a::b` in expression and type
position, and leaves relative paths, `self::`/`super::` paths, macro
calls, attributes, derives, strings, comments and `use` lines alone.
See modules/absolute-paths.md.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from pensive.skills.rust_review import RustReviewSkill

SKILL_DIR = (
    Path(__file__).resolve().parent.parent.parent / "skills" / "rust-review-playbook"
)


def _lines(skill, ctx, code: str) -> list[int]:
    ctx.get_file_content.return_value = code
    issues = skill.analyze_absolute_paths(ctx, "a.rs")["absolute_paths_issues"]
    return [i["line"] for i in issues]


@pytest.mark.unit
class TestAbsolutePathsDetector:
    """Detector: analyze_absolute_paths mirrors clippy::absolute_paths."""

    def setup_method(self) -> None:
        self.skill = RustReviewSkill()

    @pytest.mark.parametrize(
        "body",
        [
            "let ok = crate::protocol::validate(1);",
            "let m = std::fs::metadata(p)?;",
            "let v = core::mem::take(&mut x);",
            "let v = ::std::mem::take(&mut x);",
            "let v = alloc::vec::Vec::<u8>::new();",
            "let m: std::collections::HashMap<u8, u8> = Default::default();",
        ],
        ids=["crate", "std", "core", "leading-colons", "alloc", "type-position"],
    )
    def test_flags_crate_rooted_paths_of_three_segments(
        self, mock_skill_context, body
    ) -> None:
        code = f"fn f() {{\n    {body}\n}}\n"
        assert _lines(self.skill, mock_skill_context, code) == [2]

    def test_finding_names_the_path_and_the_lint(self, mock_skill_context) -> None:
        mock_skill_context.get_file_content.return_value = (
            "fn f() { crate::protocol::validate(1); }\n"
        )
        (issue,) = self.skill.analyze_absolute_paths(mock_skill_context, "a.rs")[
            "absolute_paths_issues"
        ]
        assert issue["recommendation"].startswith("`crate::protocol::validate`")
        assert "use" in issue["recommendation"]
        assert issue["clippy_lint"] == "clippy::absolute_paths"

    @pytest.mark.parametrize(
        "body",
        [
            "protocol::inner::deep();",
            "super::protocol::inner::deep();",
            "self::inner::deep();",
            "let v = crate::helper();",
            "let v = Vec::<u8>::with_capacity(1);",
            'tracing::error!(%err, "bad");',
            'std::println!("x");',
            'let s = "std::fs::metadata";',
            "// std::fs::metadata in a comment",
            "/// crate::a::b in a doc comment",
            "let d = $crate::a::b::c();",
            "crate::a::b::mac!(x);",
            "/* start\n std::fs::File\n */",
            "let v = 1; /* std::fs::File\n std::io::Read */",
        ],
        ids=[
            "relative",
            "super",
            "self",
            "two-segments",
            "type-rooted",
            "macro",
            "std-macro",
            "string",
            "comment",
            "doc-comment",
            "dollar-crate",
            "long-macro-path",
            "block-comment-body",
            "block-comment-after-code",
        ],
    )
    def test_leaves_what_clippy_leaves(self, mock_skill_context, body) -> None:
        code = f"fn f() {{\n    {body}\n}}\n"
        assert _lines(self.skill, mock_skill_context, code) == []

    def test_use_declarations_and_attributes_are_not_flagged(
        self, mock_skill_context
    ) -> None:
        code = (
            "use std::collections::HashMap;\n"
            "pub use crate::a::b::C;\n"
            "pub(crate) use std::{\n"
            "    std::sync::Arc,\n"
            "};\n"
            "#[derive(Debug, std::clone::Clone)]\n"
            '#[serde(with = "crate::a::b")]\n'
            "struct S;\n"
        )
        assert _lines(self.skill, mock_skill_context, code) == []

    def test_macro_rules_bodies_are_exempt(self, mock_skill_context) -> None:
        """A macro must spell paths absolutely to work at any call site."""
        code = (
            "macro_rules! take {\n"
            "    ($x:expr) => {{\n"
            "        ::std::mem::take(&mut $x)\n"
            "    }};\n"
            "}\n"
            "fn f() { let m = std::fs::metadata(p); }\n"
        )
        assert _lines(self.skill, mock_skill_context, code) == [6]

    def test_a_macro_whose_brace_opens_on_the_next_line_is_exempt(
        self, mock_skill_context
    ) -> None:
        """rustfmt keeps the brace on the macro_rules! line, but hand-written
        macros put it below, and the body was scanned as ordinary code.
        """
        code = (
            "macro_rules! take\n"
            "{\n"
            "    ($x:expr) => { ::std::mem::take(&mut $x) };\n"
            "}\n"
            "fn f() { let m = std::fs::metadata(p); }\n"
        )
        assert _lines(self.skill, mock_skill_context, code) == [5]

    def test_a_line_opening_with_a_dereference_is_code(
        self, mock_skill_context
    ) -> None:
        """A leading `*` is a dereference outside a block comment."""
        code = "fn f() {\n    *std::sync::Arc::get_mut(&mut x).unwrap() = 1;\n}\n"
        assert _lines(self.skill, mock_skill_context, code) == [2]

    def test_a_multi_line_doc_block_comment_is_skipped(
        self, mock_skill_context
    ) -> None:
        """Continuation lines are skipped because they sit inside the comment,
        not because they start with `*`.
        """
        code = "/**\n * Wraps std::fs::metadata::len for callers.\n */\nfn f() {}\n"
        assert _lines(self.skill, mock_skill_context, code) == []

    def test_each_occurrence_is_reported(self, mock_skill_context) -> None:
        code = (
            "fn f() {\n"
            "    let a = std::fs::metadata(p)?.len() + std::fs::metadata(q)?.len();\n"
            "    crate::a::b();\n"
            "}\n"
        )
        assert _lines(self.skill, mock_skill_context, code) == [2, 2, 3]


@pytest.mark.unit
class TestAbsolutePathsModule:
    """The module is listed by the skill and cites its source."""

    def test_skill_lists_the_module(self) -> None:
        text = (SKILL_DIR / "SKILL.md").read_text()
        assert "absolute-paths.md" in text
        assert "rust-review:absolute-paths" in text

    def test_module_cites_clippy_and_its_threshold(self) -> None:
        text = (SKILL_DIR / "modules" / "absolute-paths.md").read_text()
        assert "clippy::absolute_paths" in text
        assert "absolute-paths-max-segments" in text
        assert "absolute-paths-allowed-crates" in text


@pytest.mark.unit
def test_the_playbook_progress_items_are_numbered_in_sequence() -> None:
    """Adding absolute-paths once left two items numbered 18."""
    numbers = [
        int(n)
        for n in re.findall(
            r"^(\d+)\. `rust-review:", (SKILL_DIR / "SKILL.md").read_text(), re.M
        )
    ]
    assert numbers == list(range(1, len(numbers) + 1))


@pytest.mark.unit
@pytest.mark.parametrize(
    ("code", "lines"),
    [
        ("/* c */ let a = std::mem::swap::x();\n", [1]),
        ("/*\n c\n*/ let a = std::mem::swap::x();\n", [3]),
        ('let s = "a\n/* b";\nlet v = std::a::b::c();\n', [3]),
        ("let q = '\"';\nlet v = std::a::b::c();\n", [2]),
    ],
    ids=[
        "after-one-line-comment",
        "after-comment-close",
        "comment-opener-in-string",
        "quote-char-literal",
    ],
)
def test_code_beside_a_comment_or_string_is_still_read(
    mock_skill_context, code: str, lines: list[int]
) -> None:
    assert _lines(RustReviewSkill(), mock_skill_context, code) == lines


@pytest.mark.unit
def test_a_complete_string_opens_nothing(mock_skill_context) -> None:
    """Whole strings are replaced before the open-string check runs."""
    code = (
        'fn f() {\n    println!("hi");\n    let s = "x";\n'
        '    std::a::b::c();\n    let t = "y"; std::d::e::f();\n}\n'
    )
    assert _lines(RustReviewSkill(), mock_skill_context, code) == [4, 5]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("code", "lines"),
    [
        ('let r = r#"a"b"#; let e: std::collections::hash_map::Entry;\n', [1]),
        ('let r = r"C:\\"; let e: std::collections::hash_map::Entry;\n', [1]),
        (
            'let a = "first\nmid \\" std::a::b::c still\nend";\n'
            "let f = std::d::e::f();\n",
            [4],
        ),
    ],
    ids=["raw-hash-odd-quotes", "raw-backslash", "escaped-quote-mid-string"],
)
def test_raw_strings_and_escapes_keep_string_state_true(
    mock_skill_context, code: str, lines: list[int]
) -> None:
    assert _lines(RustReviewSkill(), mock_skill_context, code) == lines
