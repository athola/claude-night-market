"""Counts and bounds the Rust review printed wrong.

Each test pins a number a review printed wrong: every bare Cargo
requirement called an exact pin, async bodies after a multi-line
signature left unchecked, and offsets 11-19 and 100-199 never flagged.
"""

from __future__ import annotations

from pensive.skills.rust_review.cargo import CargoBuildMixin
from pensive.skills.rust_review.ownership import OwnershipMixin
from pensive.skills.rust_review_data import LARGE_OFFSET_RE


class _Ctx:
    def __init__(self, content: str) -> None:
        self.content = content

    def get_file_content(self, _path: str) -> str:
        return self.content


def test_only_an_equals_requirement_is_an_exact_pin() -> None:
    """Cargo reads "1.0" as ^1.0, so it is a range."""
    for version, pinned in (("1.0", False), ("=1.0.3", True), ("= 1.0", True)):
        deps: list[dict[str, str]] = []
        issues: list[dict[str, str]] = []
        CargoBuildMixin._check_dependency_line(f'serde = "{version}"', deps, issues, [])
        assert bool(issues) is pinned, version


def test_a_multi_line_async_signature_still_opens_the_body() -> None:
    """The body depth was taken from the signature line, which has no
    brace under rustfmt's multi-line layout.
    """
    src = "async fn fetch(\n    a: u32,\n) -> u32 {\n    std::thread::sleep(d);\n    a\n}\n"
    result = OwnershipMixin().analyze_async_patterns(_Ctx(src), "x.rs")
    assert len(result["blocking_operations"]) == 1


def test_sync_code_after_an_async_fn_is_not_flagged() -> None:
    """The body ends at its closing brace, wherever the signature was."""
    src = (
        "async fn fetch(\n    a: u32,\n) -> u32 {\n    a\n}\n"
        "fn later() {\n    std::thread::sleep(d);\n}\n"
    )
    result = OwnershipMixin().analyze_async_patterns(_Ctx(src), "x.rs")
    assert result["blocking_operations"] == []


def test_every_offset_from_ten_up_is_large() -> None:
    """11-19 and 100-199 slipped through the old alternation."""
    for n in (10, 11, 15, 19, 20, 100, 150, 1000, 5000):
        assert LARGE_OFFSET_RE.search(f"*p.offset({n})"), n
    for n in (0, 1, 9):
        assert not LARGE_OFFSET_RE.search(f"*p.offset({n})"), n
