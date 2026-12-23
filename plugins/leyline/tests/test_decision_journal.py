"""Tests for the leyline decision-journal contract implementation.

Covers the pure string transforms (scaffold creation, ID allocation,
entry append, supersession, idempotency) and the file-level apply helper
(create-if-missing, dry-run no-write).
"""

from __future__ import annotations

import contextlib
import os
import sys
import re
import subprocess
import threading
from pathlib import Path

import pytest

import leyline.decision_journal as decision_journal_module
from leyline.decision_journal import (
    append_entry,
    apply_append,
    new_file_content,
    next_id,
)

# ---------------------------------------------------------------------------
# Scaffold creation
# ---------------------------------------------------------------------------


def test_new_file_tradeoffs_has_required_markers() -> None:
    content = new_file_content("tradeoffs")
    assert "maturity: growing" in content
    assert "## Active index" in content
    assert "## Archive" in content
    # Entry template ships inside the file so the fallback path (leyline
    # absent) can still produce a correctly shaped entry.
    assert "ENTRY TEMPLATE" in content
    assert "TR-NNN" in content


def test_new_file_lessons_has_required_markers() -> None:
    content = new_file_content("lessons")
    assert "maturity: growing" in content
    assert "## Active index" in content
    assert "## Archive" in content
    assert "LL-NNN" in content


def test_new_file_rejects_unknown_kind() -> None:
    with pytest.raises(ValueError):
        new_file_content("nonsense")


# ---------------------------------------------------------------------------
# ID allocation
# ---------------------------------------------------------------------------


def test_next_id_empty_scaffold_is_001() -> None:
    assert next_id(new_file_content("tradeoffs"), "TR") == "TR-001"
    assert next_id(new_file_content("lessons"), "LL") == "LL-001"


def test_next_id_ignores_template_placeholder() -> None:
    # The footer ENTRY TEMPLATE mentions TR-NNN; it must not be counted.
    content = new_file_content("tradeoffs")
    assert next_id(content, "TR") == "TR-001"


def test_next_id_increments_after_real_entry() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Pick Postgres", "context": "Need durable storage."},
    )
    assert next_id(content, "TR") == "TR-002"


# ---------------------------------------------------------------------------
# Append behaviour
# ---------------------------------------------------------------------------


def test_append_adds_heading_and_index_row() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Pick Postgres", "context": "Need durable storage."},
    )
    assert "## TR-001: Pick Postgres" in content
    # Active index gets a scannable row referencing the new ID.
    index_region = content.split("## Active index", 1)[1].split("## ", 1)[0]
    assert "TR-001" in index_region


def test_append_inserts_entry_above_archive() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Pick Postgres", "context": "x"},
    )
    assert content.index("## TR-001:") < content.index("## Archive")


def test_tradeoff_default_status_proposed() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Pick Postgres", "context": "x"},
    )
    entry = content.split("## TR-001:", 1)[1]
    assert "Status: proposed" in entry


def test_lesson_default_status_open() -> None:
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "Cache stampede", "what_happened": "x"},
    )
    entry = content.split("## LL-001:", 1)[1]
    assert "Status: open" in entry


def test_second_append_increments_and_keeps_first() -> None:
    content = new_file_content("tradeoffs")
    content = append_entry(content, "tradeoffs", {"title": "A", "context": "x"})
    content = append_entry(content, "tradeoffs", {"title": "B", "context": "y"})
    assert "## TR-001: A" in content
    assert "## TR-002: B" in content


# ---------------------------------------------------------------------------
# Supersession
# ---------------------------------------------------------------------------


def test_supersede_flips_old_status_and_adds_backlinks() -> None:
    content = new_file_content("tradeoffs")
    content = append_entry(content, "tradeoffs", {"title": "Use REST", "context": "x"})
    content = append_entry(
        content,
        "tradeoffs",
        {"title": "Switch to gRPC", "context": "perf"},
        supersedes="TR-001",
    )
    old = content.split("## TR-001:", 1)[1].split("## TR-002:", 1)[0]
    new = content.split("## TR-002:", 1)[1]
    assert "superseded-by: TR-002" in old
    assert "Supersedes: TR-001" in new


def test_supersede_unknown_id_raises() -> None:
    content = new_file_content("tradeoffs")
    with pytest.raises(ValueError):
        append_entry(
            content,
            "tradeoffs",
            {"title": "B", "context": "x"},
            supersedes="TR-999",
        )


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------


def test_identical_append_is_idempotent() -> None:
    fields = {"title": "Pick Postgres", "context": "Need durable storage."}
    once = append_entry(new_file_content("tradeoffs"), "tradeoffs", dict(fields))
    twice = append_entry(once, "tradeoffs", dict(fields))
    assert once == twice
    assert once.count("## TR-001:") == 1


# ---------------------------------------------------------------------------
# Rich-field rendering
# ---------------------------------------------------------------------------


def test_tradeoff_renders_drivers_options_and_consequences() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {
            "title": "Adopt event-driven core",
            "context": "decoupling needed",
            "drivers": ["latency", "loose coupling"],
            "options": [
                {
                    "name": "Event bus",
                    "pros": "decoupled",
                    "cons": "harder to trace",
                    "chosen": True,
                },
                {"name": "Direct calls", "pros": "simple", "cons": "tight coupling"},
            ],
            "decision": "Use an event bus.",
            "consequences_positive": "subscribers scale independently",
            "consequences_negative": "tracing is harder",
        },
    )
    entry = content.split("## TR-001:", 1)[1]
    assert "### Decision drivers" in entry
    assert "- latency" in entry
    assert "### Options considered" in entry
    assert "Event bus (chosen)" in entry
    assert "Direct calls |" in entry
    assert "### Consequences" in entry
    assert "- Positive: subscribers scale independently" in entry
    assert "- Negative / debt accepted: tracing is harder" in entry


def test_lesson_renders_all_optional_sections() -> None:
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {
            "title": "Migration rollback",
            "what_happened": "the migration locked the table",
            "what_went_well": "we caught it in staging",
            "what_didnt_work": "the online-migration assumption",
            "root_cause": "missing CONCURRENTLY",
            "action": "add a migration lint rule",
        },
    )
    entry = content.split("## LL-001:", 1)[1]
    assert "### What happened" in entry
    assert "### What went well / where we got lucky" in entry
    assert "### What did not work" in entry
    assert "### Root cause" in entry
    assert "### Recommendation / action item" in entry


def test_append_requires_non_empty_title() -> None:
    with pytest.raises(ValueError, match="title"):
        append_entry(new_file_content("tradeoffs"), "tradeoffs", {"context": "x"})


def test_lesson_supersession_links_both_ways() -> None:
    content = new_file_content("lessons")
    content = append_entry(
        content, "lessons", {"title": "Old finding", "what_happened": "x"}
    )
    content = append_entry(
        content,
        "lessons",
        {"title": "Revised finding", "what_happened": "y"},
        supersedes="LL-001",
    )
    old = content.split("## LL-001:", 1)[1].split("## LL-002:", 1)[0]
    new = content.split("## LL-002:", 1)[1]
    assert "superseded-by: LL-002" in old
    assert "Supersedes: LL-001" in new


# ---------------------------------------------------------------------------
# Robustness: table-breaking characters and cross-tool compatibility
# ---------------------------------------------------------------------------


def test_index_row_escapes_pipe_in_title() -> None:
    """A pipe in the title must not add a stray column to the index table."""
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Use A | B routing", "context": "x"},
    )
    index = content.split("## Active index", 1)[1].split("## Decisions", 1)[0]
    row = next(ln for ln in index.splitlines() if ln.startswith("| TR-001"))
    # Four data cells (id, status, title, date) => exactly five unescaped pipes.
    assert row.replace(r"\|", "").count("|") == 5
    assert r"\|" in row


def test_append_works_on_vendored_style_scaffold() -> None:
    """Guard the contract attune:project-init's vendored fallback relies on.

    When leyline is absent, attune scaffolds the journal from its own vendored
    template. A file created that way may later be appended to by leyline, so
    leyline's appender must accept the shared structural shape: frontmatter, an
    Active index table, a Decisions section, an Archive heading, and a footer
    template. This pins that contract from leyline's side.
    """
    vendored = (
        "---\nmaturity: growing\ntype: tradeoffs\n---\n\n"
        "# Tradeoffs\n\nintro\n\n"
        "## Active index\n\n"
        "| ID | Status | Title | Date |\n"
        "|----|--------|-------|------|\n\n"
        "## Decisions\n\n"
        "## Archive\n\nnote\n\n"
        "<!-- ENTRY TEMPLATE ... TR-NNN ... -->\n"
    )
    out = append_entry(vendored, "tradeoffs", {"title": "X", "context": "y"})
    assert "## TR-001: X" in out
    assert out.index("## TR-001:") < out.index("## Archive")
    index = out.split("## Active index", 1)[1].split("## Decisions", 1)[0]
    assert "TR-001" in index


# ---------------------------------------------------------------------------
# Adversarial inputs (regression guards for reviewed findings)
# ---------------------------------------------------------------------------


def test_newline_in_title_does_not_inject_a_heading() -> None:
    """A newline in the title must not forge a second `## TR-` heading."""
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Real\n## TR-050: injected", "context": "x"},
    )
    headings = re.findall(r"^## TR-\d+:", content, re.M)
    assert headings == ["## TR-001:"]
    assert next_id(content, "TR") == "TR-002"


def test_next_id_does_not_collide_past_999() -> None:
    """IDs beyond 999 must keep incrementing, not wrap to a collision."""
    content = "## TR-999:\n## TR-1000:\n"
    assert next_id(content, "TR") == "TR-1001"


def test_options_table_escapes_pipes_in_cells() -> None:
    """A pipe in an option's pros/cons must not add a stray column."""
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {
            "title": "Pick",
            "options": [
                {"name": "A", "pros": "fast | cheap", "cons": "x", "chosen": True}
            ],
        },
    )
    row = next(ln for ln in content.splitlines() if ln.startswith("| A (chosen)"))
    assert row.replace(r"\|", "").count("|") == 4  # 3 cells => 4 pipes


def test_append_to_malformed_file_raises_clear_error() -> None:
    """A file missing a structural marker yields a named error, not a bare one."""
    broken = "# Tradeoffs\n\nno markers here\n"
    with pytest.raises(ValueError, match="malformed"):
        append_entry(broken, "tradeoffs", {"title": "X", "context": "y"})


def test_whitespace_only_title_rejected() -> None:
    """A whitespace-only title is rejected like an empty one."""
    with pytest.raises(ValueError, match="title"):
        append_entry(new_file_content("tradeoffs"), "tradeoffs", {"title": "   "})


def test_supersede_entry_without_status_line_raises() -> None:
    """Superseding a hand-edited entry that lost its Status line errors."""
    content = new_file_content("tradeoffs")
    content = append_entry(content, "tradeoffs", {"title": "Old", "context": "x"})
    # Simulate a hand-edit that removed the Status line.
    content = content.replace("- Status: proposed\n", "", 1)
    with pytest.raises(ValueError, match="Status"):
        append_entry(
            content, "tradeoffs", {"title": "New", "context": "y"}, supersedes="TR-001"
        )


def test_unicode_title_round_trips() -> None:
    """Unicode titles render in both heading and index."""
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "採用 gRPC", "context": "x"},
    )
    assert "## TR-001: 採用 gRPC" in content


def test_same_core_different_status_is_still_deduped() -> None:
    """The dedup key ignores volatile fields (status), so no duplicate."""
    base = {"title": "Pick Postgres", "context": "durable"}
    content = append_entry(new_file_content("tradeoffs"), "tradeoffs", dict(base))
    content2 = append_entry(content, "tradeoffs", {**base, "status": "accepted"})
    assert content2.count("## TR-001:") == 1
    assert "## TR-002:" not in content2


# ---------------------------------------------------------------------------
# File-level apply helper
# ---------------------------------------------------------------------------


def test_apply_append_creates_file_when_missing(tmp_path: Path) -> None:
    target = tmp_path / "docs" / "tradeoffs.md"
    apply_append(target, "tradeoffs", {"title": "A", "context": "x"})
    assert target.exists()
    assert "## TR-001: A" in target.read_text()


def test_apply_append_dry_run_writes_nothing(tmp_path: Path) -> None:
    target = tmp_path / "docs" / "tradeoffs.md"
    result = apply_append(
        target, "tradeoffs", {"title": "A", "context": "x"}, dry_run=True
    )
    assert not target.exists()
    assert "## TR-001: A" in result  # returns what it *would* write


class TestConcurrentAppends:
    """Two sessions appending at once must not lose an entry.

    ``apply_append`` read the file, derived ``next_id`` from the content it
    had just read, and replaced the whole file with ``write_text``. With no
    lock, the second writer's read happened before the first writer's
    write, so its rewrite dropped the first entry outright rather than
    merely colliding on an id. This repository runs autonomous sessions
    that each record lessons, so the race is the expected case.
    """

    def test_parallel_appends_all_survive(self, tmp_path: Path) -> None:
        """Every appended entry is present after concurrent writers finish."""
        journal = tmp_path / "lessons-learned.md"
        writers = 8
        barrier = threading.Barrier(writers)
        errors: list[BaseException] = []

        def append(index: int) -> None:
            try:
                barrier.wait(timeout=10)
                apply_append(
                    journal,
                    "lessons",
                    {"title": f"Lesson {index}", "what_happened": f"event {index}"},
                )
            except BaseException as exc:  # noqa: BLE001 - re-raised below
                errors.append(exc)

        threads = [threading.Thread(target=append, args=(i,)) for i in range(writers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        assert not errors, f"a writer raised: {errors}"
        content = journal.read_text(encoding="utf-8")
        missing = [i for i in range(writers) if f"Lesson {i}" not in content]
        assert not missing, (
            f"{len(missing)} of {writers} entries were lost to a concurrent "
            f"append: {missing}"
        )

    def test_ids_are_unique_after_parallel_appends(self, tmp_path: Path) -> None:
        """No two surviving entries share an id."""
        journal = tmp_path / "tradeoffs.md"
        writers = 6
        barrier = threading.Barrier(writers)

        def append(index: int) -> None:
            barrier.wait(timeout=10)
            apply_append(
                journal,
                "tradeoffs",
                {"title": f"Tradeoff {index}", "context": f"chose {index}"},
            )

        threads = [threading.Thread(target=append, args=(i,)) for i in range(writers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=30)

        ids = re.findall(r"^## (TR-\d+):", journal.read_text(encoding="utf-8"), re.M)
        assert len(ids) == writers
        assert len(set(ids)) == len(ids), f"duplicate ids: {sorted(ids)}"


class TestLockfileIsNotAWorkingTreeArtifact:
    """The lock outlives the append, so git must be told to ignore it.

    ``_journal_lock`` deliberately keeps the lockfile beside the journal
    rather than unlinking it, because deleting it races the next writer
    that already holds a descriptor on it. The cost is a file that shows
    up in ``git status`` after every append and that ``git add -A`` will
    happily commit. The root ``.gitignore`` carried a bare ``.lock``,
    which matches a file *named* ``.lock`` and not this suffix.
    """

    def test_lock_path_sits_next_to_the_journal(self, tmp_path: Path) -> None:
        """Pin the name the .gitignore rule has to match."""
        journal = tmp_path / "lessons-learned.md"
        apply_append(journal, "lessons", {"title": "A", "what_happened": "x"})
        assert (tmp_path / "lessons-learned.md.lock").exists()

    def test_repository_ignores_journal_lockfiles(self) -> None:
        """``git check-ignore`` must claim both journals' lockfiles."""
        repo_root = Path(__file__).resolve().parents[3]
        if not (repo_root / ".git").exists():
            pytest.skip("not a git checkout")
        for journal in ("docs/lessons-learned.md", "docs/tradeoffs.md"):
            result = subprocess.run(
                ["git", "check-ignore", "-q", f"{journal}.lock"],
                cwd=repo_root,
                capture_output=True,
                check=False,  # the return code is the assertion
            )
            assert result.returncode == 0, (
                f"{journal}.lock is not gitignored, so every journal append "
                f"leaves an untracked file that 'git add -A' can commit. A "
                f"bare '.lock' pattern does not match this suffix; '*.md.lock' "
                f"does."
            )


def test_journal_write_flushes_to_disk_before_the_rename(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The temp file reaches disk before it replaces the target.

    GIVEN a target file to replace
    WHEN it is written atomically
    THEN os.fsync runs on the temp file before os.replace publishes it,
    and on the directory after, so a crash cannot lose the data or the
    rename.
    """
    events: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def _fsync(fd: int) -> None:
        events.append("fsync")
        real_fsync(fd)

    def _replace(src: str, dst: str) -> None:
        events.append("replace")
        real_replace(src, dst)

    monkeypatch.setattr(os, "fsync", _fsync)
    monkeypatch.setattr(os, "replace", _replace)
    target = tmp_path / "journal.md"

    apply_append(target, "tradeoffs", {"title": "A", "context": "x"})

    assert events == ["fsync", "replace", "fsync"]


def test_directory_sync_is_skipped_on_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows cannot open a directory to fsync it.

    GIVEN the platform reports win32
    WHEN a file is written atomically
    THEN only the temp file is synced, and the write still succeeds.
    """
    events: list[str] = []
    real_fsync = os.fsync

    def _fsync(fd: int) -> None:
        events.append("fsync")
        real_fsync(fd)

    monkeypatch.setattr(os, "fsync", _fsync)
    # The journal lock has its own win32 branch, which needs msvcrt; this
    # test is about the directory fsync, so the lock is held as a no-op.
    monkeypatch.setattr(
        decision_journal_module, "file_lock", lambda _path: contextlib.nullcontext()
    )
    monkeypatch.setattr(sys, "platform", "win32")
    target = tmp_path / "journal.md"

    apply_append(target, "tradeoffs", {"title": "A", "context": "x"})

    assert events == ["fsync"]
    assert target.exists()


def test_apply_append_keeps_a_shared_journal_readable(tmp_path: Path) -> None:
    """The journals are committed docs; an append must not narrow them to 0600."""
    target = tmp_path / "docs" / "tradeoffs.md"
    apply_append(target, "tradeoffs", {"title": "A", "context": "x"})
    target.chmod(0o644)
    apply_append(target, "tradeoffs", {"title": "B", "context": "y"})
    assert target.stat().st_mode & 0o777 == 0o644


# ---------------------------------------------------------------------------
# Prose wrapping (LL-016: the repo's markdown hook rejected unwrapped output)
# ---------------------------------------------------------------------------

_LONG_PROSE = (
    "The fix-pr round reverted each change and confirmed its test failed, "
    "but a sibling input next to the tested one regressed and only a "
    "separate pre-push review of the redirect form caught it."
)


def _prose_lines(entry: str) -> list[str]:
    """Lines the wrap rule governs: not tables, headings or HTML comments."""
    return [
        line
        for line in entry.splitlines()
        if line.strip() and not line.lstrip().startswith(("|", "#", "<!--"))
    ]


def test_lesson_prose_sections_wrap_at_80_columns() -> None:
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {
            "title": "Wrap check",
            "what_happened": _LONG_PROSE,
            "root_cause": _LONG_PROSE,
        },
    )
    entry = content.split("## LL-001:", 1)[1]
    overlong = [line for line in _prose_lines(entry) if len(line) > 80]
    assert overlong == []
    # Wrapping moves line breaks only: the words survive in order.
    section = entry.split("### What happened\n\n", 1)[1].split("\n\n", 1)[0]
    assert " ".join(section.split()) == _LONG_PROSE


def test_list_items_wrap_with_a_hanging_indent() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Drivers wrap", "drivers": [_LONG_PROSE, "short"]},
    )
    section = content.split("### Decision drivers\n\n", 1)[1]
    lines = section.split("\n- short", 1)[0].splitlines()
    assert lines[0].startswith("- ")
    assert all(line.startswith("  ") for line in lines[1:])
    assert all(len(line) <= 80 for line in lines)


def test_consequence_bullets_wrap_at_80_columns() -> None:
    content = append_entry(
        new_file_content("tradeoffs"),
        "tradeoffs",
        {"title": "Cons wrap", "consequences_negative": _LONG_PROSE},
    )
    entry = content.split("### Consequences\n\n", 1)[1]
    assert all(len(line) <= 80 for line in entry.splitlines())
    assert entry.startswith("- Negative / debt accepted: ")


def test_wrapping_never_splits_an_inline_code_span() -> None:
    span = "`cat </dev/zero with several spaced words inside`"
    text = "padding " * 8 + span + " tail words follow it"
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "Code span", "what_happened": text},
    )
    assert span in content


def test_paragraph_breaks_inside_a_field_survive_wrapping() -> None:
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "Paragraphs", "what_happened": "First paragraph.\n\nSecond one."},
    )
    assert "First paragraph.\n\nSecond one." in content


@pytest.mark.parametrize(
    "block",
    [
        "Steps:\n- one\n- two",
        "1. first\n2. second",
        "```\nrun  x\n  indented\n\nafter a blank line\n```",
        "    indented  code\n    second line",
        "~~~\nx  y\n\nz\n~~~",
        "```\n~~~ not a close\n\nkeep  this\n\nend\n```",
    ],
    ids=[
        "bullets",
        "numbered",
        "fence-with-blank-line",
        "indented-code",
        "tilde-fence",
        "tilde-line-inside-backticks",
    ],
)
def test_lists_and_code_in_a_field_keep_their_lines(block: str) -> None:
    """Wrapping joined every line of a paragraph, so a repro list or a stack
    trace recorded in a lesson came out as one run-on line.
    """
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "Blocks", "what_happened": f"Intro.\n\n{block}\n\nOutro."},
    )
    assert f"Intro.\n\n{block}\n\nOutro." in content


def test_a_heading_line_inside_a_fence_is_still_escaped() -> None:
    """The journal is read by heading and its parser does not track fences,
    so a `#` line in pasted code is escaped there too: `## LL-999:` inside a
    fence would otherwise allocate an id.
    """
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "Fence", "what_happened": "```sh\n## LL-999: x\n```"},
    )
    assert "```sh\n\\## LL-999: x\n```" in content


def test_an_unbreakable_url_is_left_whole() -> None:
    url = "https://example.com/" + "a" * 90
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "URL", "what_happened": f"See {url} for detail."},
    )
    assert url in content


@pytest.mark.parametrize("kind", ["tradeoffs", "lessons"])
def test_fresh_scaffold_has_no_prose_past_80_columns(kind: str) -> None:
    overlong = [line for line in _prose_lines(new_file_content(kind)) if len(line) > 80]
    assert overlong == []


def test_append_entry_neutralizes_heading_in_free_text() -> None:
    """A context paragraph starting `## LL-999:` became a real heading, so
    the next id jumped to LL-1000 (LEY-5).
    """
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {
            "title": "Quote a heading",
            "what_happened": "## LL-999: pasted\n\n## Archive",
        },
    )
    assert next_id(content, "LL") == "LL-002"
    assert content.count("\n## Archive") == 1


@pytest.mark.parametrize("kind", ["lessons", "tradeoffs"])
def test_meta_fields_cannot_start_a_heading(kind: str) -> None:
    """A newline in `phase` put `## X-999:` at the start of a line (LEY-5)."""
    prefix = "LL" if kind == "lessons" else "TR"
    content = append_entry(
        new_file_content(kind),
        kind,
        {"title": "t", "context": "c", "phase": f"x\n## {prefix}-999: forged"},
    )
    assert next_id(content, prefix) == f"{prefix}-002"


@pytest.mark.parametrize("kind", ["lessons", "tradeoffs"])
@pytest.mark.parametrize("field", ["status", "date"])
def test_status_and_date_cannot_start_a_heading(kind: str, field: str) -> None:
    """`status` and `date` reached the entry and the index row raw, so a
    newline in either forged a heading the id allocator then matched.
    """
    prefix = "LL" if kind == "lessons" else "TR"
    content = append_entry(
        new_file_content(kind),
        kind,
        {"title": "real", "context": "c", field: f"open\n\n## {prefix}-999: forged"},
    )
    assert next_id(content, prefix) == f"{prefix}-002"
    assert f"\n## {prefix}-999" not in content


def test_status_cannot_add_a_column_to_the_index_row() -> None:
    content = append_entry(
        new_file_content("lessons"),
        "lessons",
        {"title": "real", "status": "open | forged"},
    )
    row = next(ln for ln in content.splitlines() if ln.startswith("| LL-001 "))
    assert row.count(" | ") == 3
