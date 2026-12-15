"""Tests for CCR (reversible compression) in the conserve plugin.

Ported from headroomlabs-ai/headroom's CCR idea: when a single tool output is
large, archive the original to an external cache keyed by a content-addressed
handle, add one line naming the archive and its retrieval command, and let a
later turn fetch the original (or a slice) on demand via context_retrieve.py.
The output itself stays whole in context, so the note echoes none of it.

These tests are written before the implementation (TDD RED phase). They drive
the public API of two modules:

- hooks/tool_output_summarizer.py: get_ccr_threshold, should_archive,
  archive_large_output, build_handle_note, extract_tool_response_text, main
- scripts/context_retrieve.py: resolve_handle, slice_content, grep_content,
  main
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import sys
import time
import uuid
from pathlib import Path

import pytest

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = PLUGIN_ROOT / "hooks"
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"

# Named constants (avoid PLR2004 magic values in assertions).
DEFAULT_THRESHOLD = 25_000
SMALL_THRESHOLD = 100
HANDLE_HEX_LEN = 12
HEAD_LINES = 3
TAIL_LINES = 2
RETENTION_DAYS_DEFAULT = 7
RETENTION_DAYS_OVERRIDE = 3
OLD_AGE_DAYS = 10
SECONDS_PER_DAY = 86_400


def _load_module(module_path: Path):
    """Load a module by path via importlib (conftest pattern).

    A unique module name is used so repeated loads stay isolated.
    """
    unique = f"{module_path.stem}_{uuid.uuid4().hex[:8]}"
    spec = importlib.util.spec_from_file_location(unique, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load module spec for {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[unique] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def summarizer():
    """Load the tool_output_summarizer hook module."""
    return _load_module(HOOKS_DIR / "tool_output_summarizer.py")


@pytest.fixture
def retriever():
    """Load the context_retrieve CLI module (lives in scripts/)."""
    return _load_module(SCRIPTS_DIR / "context_retrieve.py")


# ---------------------------------------------------------------------------
# Threshold + archive decision
# ---------------------------------------------------------------------------


def test_get_ccr_threshold_default(summarizer, monkeypatch):
    monkeypatch.delenv("CONSERVE_CCR_THRESHOLD", raising=False)
    assert summarizer.get_ccr_threshold() == DEFAULT_THRESHOLD


def test_get_ccr_threshold_env_override(summarizer, monkeypatch):
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    assert summarizer.get_ccr_threshold() == SMALL_THRESHOLD


def test_get_ccr_threshold_invalid_env_falls_back(summarizer, monkeypatch):
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", "not-a-number")
    assert summarizer.get_ccr_threshold() == DEFAULT_THRESHOLD


def test_should_archive_below_threshold_is_false(summarizer):
    assert summarizer.should_archive("x" * 50, threshold=SMALL_THRESHOLD) is False


def test_should_archive_at_threshold_is_true(summarizer):
    assert summarizer.should_archive("x" * SMALL_THRESHOLD, threshold=SMALL_THRESHOLD)


# ---------------------------------------------------------------------------
# Archiving (content-addressed, reversible)
# ---------------------------------------------------------------------------


def test_archive_writes_file_and_returns_handle(summarizer, tmp_path):
    text = "FATAL: boom\n" + ("line\n" * 1000)
    handle = summarizer.archive_large_output(text, archive_dir=tmp_path)

    assert handle.startswith("ccr-")
    assert len(handle) == len("ccr-") + HANDLE_HEX_LEN
    archived = tmp_path / f"{handle}.txt"
    assert archived.exists()
    assert archived.read_text(encoding="utf-8") == text


def test_archive_handle_is_stable_for_same_content(summarizer, tmp_path):
    text = "same content " * 500
    h1 = summarizer.archive_large_output(text, archive_dir=tmp_path)
    h2 = summarizer.archive_large_output(text, archive_dir=tmp_path)
    assert h1 == h2


def test_archive_handle_differs_for_different_content(summarizer, tmp_path):
    h1 = summarizer.archive_large_output("alpha " * 500, archive_dir=tmp_path)
    h2 = summarizer.archive_large_output("beta " * 500, archive_dir=tmp_path)
    assert h1 != h2


# ---------------------------------------------------------------------------
# Atomic write (concurrent same-hash writers must not corrupt the file)
# ---------------------------------------------------------------------------


def test_archive_write_leaves_no_temp_file(summarizer, tmp_path):
    """A successful archive write produces only the final ``.txt`` file.

    tempfile + os.replace must clean up after itself so the archive dir does
    not accumulate stray temp files alongside the content-addressed handles.
    """
    text = "payload line\n" * 200
    handle = summarizer.archive_large_output(text, archive_dir=tmp_path)

    archived = tmp_path / f"{handle}.txt"
    assert archived.read_text(encoding="utf-8") == text
    leftovers = [p.name for p in tmp_path.iterdir() if not p.name.endswith(".txt")]
    assert leftovers == [], f"unexpected non-archive files: {leftovers}"


def test_archive_write_uses_atomic_replace(summarizer, tmp_path, monkeypatch):
    """The write must go through os.replace (atomic rename).

    When the rename fails mid-write, no partial target file and no leftover
    temp file may remain, so a concurrent reader never sees a half-written
    handle.
    """

    def _boom(*_args, **_kwargs):
        raise OSError("rename failed")

    monkeypatch.setattr(summarizer.os, "replace", _boom)

    with pytest.raises(OSError, match="rename failed"):
        summarizer.archive_large_output("x" * 500, archive_dir=tmp_path)

    assert list(tmp_path.glob("ccr-*.txt")) == []
    assert list(tmp_path.iterdir()) == []


def test_failed_temp_cleanup_still_raises_the_original_error(
    summarizer, tmp_path, monkeypatch
):
    """A failed temp-file cleanup never masks the rename error.

    When both the rename and the unlink fail, the caller sees the rename
    error, which is the one that says what went wrong.
    """

    def _rename_fails(*_args, **_kwargs):
        raise OSError("rename failed")

    def _unlink_fails(*_args, **_kwargs):
        raise OSError("unlink failed")

    monkeypatch.setattr(summarizer.os, "replace", _rename_fails)
    monkeypatch.setattr(summarizer.os, "unlink", _unlink_fails)

    with pytest.raises(OSError, match="rename failed"):
        summarizer.archive_large_output("x" * 500, archive_dir=tmp_path)
    assert list(tmp_path.glob("ccr-*.txt")) == []


# ---------------------------------------------------------------------------
# Retention cleanup (archives must not grow unbounded across sessions)
# ---------------------------------------------------------------------------


def test_get_ccr_retention_days_default(summarizer, monkeypatch):
    monkeypatch.delenv("CONSERVE_CCR_RETENTION_DAYS", raising=False)
    assert summarizer.get_ccr_retention_days() == RETENTION_DAYS_DEFAULT


def test_get_ccr_retention_days_env_override(summarizer, monkeypatch):
    monkeypatch.setenv("CONSERVE_CCR_RETENTION_DAYS", str(RETENTION_DAYS_OVERRIDE))
    assert summarizer.get_ccr_retention_days() == RETENTION_DAYS_OVERRIDE


def test_get_ccr_retention_days_invalid_falls_back(summarizer, monkeypatch):
    monkeypatch.setenv("CONSERVE_CCR_RETENTION_DAYS", "not-a-number")
    assert summarizer.get_ccr_retention_days() == RETENTION_DAYS_DEFAULT


def test_cleanup_deletes_old_keeps_new(summarizer, tmp_path):
    old = tmp_path / "ccr-oldoldoldold.txt"
    new = tmp_path / "ccr-newnewnewnew.txt"
    old.write_text("stale", encoding="utf-8")
    new.write_text("fresh", encoding="utf-8")

    backdated = time.time() - OLD_AGE_DAYS * SECONDS_PER_DAY
    os.utime(old, (backdated, backdated))

    removed = summarizer.context_archive_cleanup(
        tmp_path, max_age_days=RETENTION_DAYS_DEFAULT
    )

    assert removed == 1
    assert not old.exists()
    assert new.exists()


def test_cleanup_only_touches_ccr_files(summarizer, tmp_path):
    ccr = tmp_path / "ccr-oldoldoldold.txt"
    other = tmp_path / "notes.txt"
    ccr.write_text("stale", encoding="utf-8")
    other.write_text("keep me", encoding="utf-8")

    backdated = time.time() - OLD_AGE_DAYS * SECONDS_PER_DAY
    os.utime(ccr, (backdated, backdated))
    os.utime(other, (backdated, backdated))

    removed = summarizer.context_archive_cleanup(
        tmp_path, max_age_days=RETENTION_DAYS_DEFAULT
    )

    assert removed == 1
    assert not ccr.exists()
    assert other.exists()


def test_cleanup_skips_an_archive_it_cannot_remove(
    summarizer, tmp_path, monkeypatch, caplog
):
    """One undeletable archive is logged; the rest are still removed."""
    stuck = tmp_path / "ccr-stuckstuckst.txt"
    gone = tmp_path / "ccr-gonegonegone.txt"
    for path in (stuck, gone):
        path.write_text("stale", encoding="utf-8")
        backdated = time.time() - OLD_AGE_DAYS * SECONDS_PER_DAY
        os.utime(path, (backdated, backdated))
    real_unlink = Path.unlink

    def _refuse_stuck(self, *args, **kwargs):
        if self == stuck:
            raise PermissionError("immutable")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", _refuse_stuck)
    with caplog.at_level("WARNING"):
        removed = summarizer.context_archive_cleanup(
            tmp_path, max_age_days=RETENTION_DAYS_DEFAULT
        )

    assert removed == 1
    assert stuck.exists()
    assert not gone.exists()
    assert "CCR cleanup could not remove" in caplog.text


def test_cleanup_missing_dir_returns_zero(summarizer, tmp_path):
    assert summarizer.context_archive_cleanup(tmp_path / "does-not-exist") == 0


# ---------------------------------------------------------------------------
# Handle note
# ---------------------------------------------------------------------------


def test_handle_note_names_handle_counts_and_retrieval(summarizer):
    text = "\n".join(f"line-{i}" for i in range(100))
    handle = "ccr-deadbeef0000"

    note = summarizer.build_handle_note(text, handle)

    assert handle in note
    assert "100 lines" in note
    assert "verbatim" in note  # names the archive as the authoritative copy
    assert "context_retrieve.py" in note
    assert "--grep" in note


def test_handle_note_echoes_none_of_the_output(summarizer):
    # Given an output that stays whole in context
    text = "\n".join(f"line-{i}" for i in range(100))
    # When the note is built, Then no line of it is repeated: a head/tail
    # digest beside the full result only added tokens to the turn.
    note = summarizer.build_handle_note(text, "ccr-aaaaaaaaaaaa")
    assert "line-0" not in note
    assert "line-99" not in note


def test_handle_note_stays_short_for_any_output_size(summarizer):
    script = len(str(summarizer.RETRIEVE_SCRIPT))
    for text in ("x" * 50_000, "\n".join(["y" * 300] * 2_000)):
        note = summarizer.build_handle_note(text, "ccr-aaaaaaaaaaaa")
        assert len(note) < script + 300


def test_handle_note_retrieve_command_names_a_real_script(summarizer):
    # The model's Bash has no CLAUDE_PLUGIN_ROOT, so a literal placeholder in
    # the hint is a command that cannot run. The path must be resolved.
    note = summarizer.build_handle_note("a\nb", "ccr-aaaaaaaaaaaa")
    assert "${CLAUDE_PLUGIN_ROOT}" not in note
    script = next(
        token for token in note.split() if token.endswith("context_retrieve.py")
    )
    assert Path(script).is_file()


# ---------------------------------------------------------------------------
# tool_response extraction (handles str and dict shapes)
# ---------------------------------------------------------------------------


def test_extract_tool_response_text_from_str(summarizer):
    assert summarizer.extract_tool_response_text({"tool_response": "hello"}) == "hello"


def test_extract_tool_response_text_from_dict_stdout(summarizer):
    payload = {"tool_response": {"stdout": "out", "stderr": "err"}}
    text = summarizer.extract_tool_response_text(payload)
    assert "out" in text
    assert "err" in text


def test_extract_tool_response_text_from_read_file_content(summarizer):
    # Read nests its text under file.content; a JSON dump of the envelope
    # would hide line structure and defeat the line-based digest.
    payload = {
        "tool_response": {
            "type": "text",
            "file": {"filePath": "/x.md", "content": "first\nsecond"},
        }
    }
    assert summarizer.extract_tool_response_text(payload) == "first\nsecond"


def test_extract_tool_response_text_missing_is_empty(summarizer):
    assert summarizer.extract_tool_response_text({}) == ""


def test_extract_tool_response_text_unknown_dict_falls_back_to_json(summarizer):
    # Given a dict with no recognized text keys
    payload = {"tool_response": {"exitCode": 1, "meta": {"k": "v"}}}
    # When extracting, Then nothing is silently dropped (JSON dump)
    text = summarizer.extract_tool_response_text(payload)
    assert "exitCode" in text
    assert "meta" in text


def test_extract_tool_response_text_other_type_is_stringified(summarizer):
    # A list payload (unexpected shape) is stringified, not dropped.
    assert summarizer.extract_tool_response_text({"tool_response": [1, 2]}) == "[1, 2]"


# ---------------------------------------------------------------------------
# main() integration
# ---------------------------------------------------------------------------


def _run_main(module, hook_input, monkeypatch, capsys):
    """Feed hook_input via stdin to module.main() and capture stdout."""
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(hook_input)))
    rc = module.main()
    captured = capsys.readouterr()
    return rc, captured.out


def test_main_archives_large_single_output(summarizer, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    big = "FATAL marker\n" + ("noise line\n" * 200)
    hook_input = {"tool_name": "Bash", "tool_response": {"stdout": big}}

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    archive_dir = tmp_path / ".claude" / "context-archive"
    archived = list(archive_dir.glob("ccr-*.txt"))
    assert len(archived) == 1, "large output should be archived to a handle"
    # The handle is surfaced to the model via additionalContext.
    payload = json.loads(out)
    ctx = payload["hookSpecificOutput"]["additionalContext"]
    assert archived[0].stem in ctx
    assert "context_retrieve.py" in ctx
    assert "FATAL marker" not in ctx
    assert "noise line" not in ctx


def test_main_skips_a_bash_result_claude_code_already_persisted(
    summarizer, monkeypatch, tmp_path, capsys
):
    """A Bash result past the inline limit is already saved whole by Claude Code.

    Measured on CLI 2.1.328: for 40,560 chars of output the hook received
    the first 30,000 (the read-back window) plus persistedOutputPath, and the
    model saw a 2,000-char preview and that path. An archive here would be a
    truncated copy of a file that already holds the whole output.
    """
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    hook_input = {
        "tool_name": "Bash",
        "tool_response": {
            "stdout": "line\n" * 6_000,
            "stderr": "",
            "interrupted": False,
            "isImage": False,
            "persistedOutputPath": str(tmp_path / "tool-results" / "b1.txt"),
            "persistedOutputSize": 40_560,
        },
    }

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert not (tmp_path / ".claude" / "context-archive").exists()
    assert "ccr-" not in out


@pytest.mark.parametrize("tool_name", ["Shell", "Read"])
def test_main_skips_a_cursor_payload(
    summarizer, monkeypatch, tmp_path, capsys, tool_name
):
    """Cursor writes long tool output to files itself, so CCR has nothing to add.

    Shape from a cursor-agent 2026.11.19 probe: tool_name "Shell", the output
    in tool_output as a JSON string holding all 40,000 printed chars, and
    cursor_version on every hook input.
    """
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    hook_input = {
        "hook_event_name": "postToolUse",
        "cursor_version": "2026.11.19",
        "tool_name": tool_name,
        "tool_output": json.dumps({"output": "p" * 40_000}),
        "tool_response": {"stdout": "p" * 40_000},
    }

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert out.strip() == ""
    assert not (tmp_path / ".claude" / "context-archive").exists()


def test_main_large_read_is_not_archived_or_echoed(
    summarizer, monkeypatch, tmp_path, capsys
):
    """A Read result is the file it read, which is still on disk after /clear.

    Regression: a 27K-char Read once came back whole as additionalContext.
    An archive of it would be a second copy of a file the model can read
    again, and its handle note was injected on every large Read.
    """
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    body = "\n".join(f"row {i} " + "y" * 200 for i in range(200))
    hook_input = {
        "tool_name": "Read",
        "tool_response": {"type": "text", "file": {"filePath": "/f", "content": body}},
    }

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert out.strip() == ""
    assert not (tmp_path / ".claude" / "context-archive").exists()


def test_main_still_archives_a_large_grep_result(
    summarizer, monkeypatch, tmp_path, capsys
):
    """Grep has no file of its own, so a large result keeps its archive."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    hook_input = {"tool_name": "Grep", "tool_response": {"content": "m\n" * 300}}

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert "ccr-" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert list((tmp_path / ".claude" / "context-archive").glob("ccr-*.txt"))


def test_main_small_output_not_archived(summarizer, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(DEFAULT_THRESHOLD))
    hook_input = {"tool_name": "Bash", "tool_response": {"stdout": "tiny output"}}

    rc, _ = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    archive_dir = tmp_path / ".claude" / "context-archive"
    assert not archive_dir.exists() or not list(archive_dir.glob("ccr-*.txt"))


def test_main_is_fail_open_when_archive_errors(
    summarizer, monkeypatch, tmp_path, capsys
):
    # Given archiving raises (e.g. disk error), When the hook runs,
    # Then it never propagates the error into the host (returns 0).
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))

    # A regular file where the archive directory belongs: mkdir raises a
    # real OSError, the same one a read-only or full volume produces.
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude" / "context-archive").write_text("not a directory")
    hook_input = {"tool_name": "Bash", "tool_response": {"stdout": "x" * 500}}

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert out.strip() == ""  # no digest emitted, no crash


def test_main_runs_the_retention_sweep_when_the_sample_hits(
    summarizer, monkeypatch, tmp_path, capsys
):
    """The probabilistic sweep removes expired archives when it fires."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    archive_dir = tmp_path / ".claude" / "context-archive"
    archive_dir.mkdir(parents=True)
    expired = archive_dir / "ccr-expiredexpir.txt"
    expired.write_text("stale", encoding="utf-8")
    backdated = time.time() - OLD_AGE_DAYS * SECONDS_PER_DAY
    os.utime(expired, (backdated, backdated))
    # random is the nondeterministic input; pin it below the sampling gate.
    monkeypatch.setattr(summarizer.random, "random", lambda: 0.0)
    hook_input = {"tool_name": "Bash", "tool_response": {"stdout": "y" * 500}}

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert "ccr-" in out
    assert not expired.exists()
    assert len(list(archive_dir.glob("ccr-*.txt"))) == 1


def test_main_skips_the_retention_sweep_when_the_sample_misses(
    summarizer, monkeypatch, tmp_path, capsys
):
    """Above the sampling gate, expired archives are left for a later call."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    archive_dir = tmp_path / ".claude" / "context-archive"
    archive_dir.mkdir(parents=True)
    expired = archive_dir / "ccr-expiredexpir.txt"
    expired.write_text("stale", encoding="utf-8")
    backdated = time.time() - OLD_AGE_DAYS * SECONDS_PER_DAY
    os.utime(expired, (backdated, backdated))
    monkeypatch.setattr(summarizer.random, "random", lambda: 0.99)
    hook_input = {"tool_name": "Bash", "tool_response": {"stdout": "y" * 500}}

    rc, _ = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert expired.exists()


def test_main_ignores_non_target_tools(summarizer, monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CONSERVE_CCR_THRESHOLD", str(SMALL_THRESHOLD))
    hook_input = {"tool_name": "Write", "tool_response": {"stdout": "x" * 500}}

    rc, out = _run_main(summarizer, hook_input, monkeypatch, capsys)

    assert rc == 0
    assert out.strip() == ""  # no processing for non-verbose tools


# ---------------------------------------------------------------------------
# context_retrieve.py
# ---------------------------------------------------------------------------


def test_resolve_handle_with_and_without_suffix(retriever, tmp_path):
    target = tmp_path / "ccr-abc123abc123.txt"
    target.write_text("payload", encoding="utf-8")

    assert retriever.resolve_handle("ccr-abc123abc123", tmp_path) == target
    assert retriever.resolve_handle("ccr-abc123abc123.txt", tmp_path) == target


def test_resolve_handle_missing_raises(retriever, tmp_path):
    with pytest.raises(FileNotFoundError):
        retriever.resolve_handle("ccr-doesnotexist", tmp_path)


def test_resolve_handle_rejects_path_traversal(retriever, tmp_path):
    """Traversal handles resolve inside archive_dir only.

    Even when a same-named file exists just outside the dir, the handle must
    not escape. Path(name).name strips directory components; this test pins
    that guarantee so a future refactor (e.g. dropping .name) cannot silently
    reintroduce a traversal read. ``../passwd`` would reach the planted
    outside file if the basename confinement regressed.
    """
    outside = tmp_path.parent / "passwd.txt"
    outside.write_text("leaked", encoding="utf-8")
    try:
        for handle in (
            "../../etc/passwd",
            "../passwd",
            "/etc/passwd",
            "..%2f..%2fpasswd",
        ):
            with pytest.raises(FileNotFoundError):
                retriever.resolve_handle(handle, tmp_path)
    finally:
        outside.unlink(missing_ok=True)


def test_slice_content_full(retriever):
    text = "a\nb\nc\nd"
    assert retriever.slice_content(text) == text


def test_slice_content_head_and_tail(retriever):
    text = "\n".join(str(i) for i in range(10))
    assert retriever.slice_content(text, head=HEAD_LINES) == "0\n1\n2"
    assert retriever.slice_content(text, tail=TAIL_LINES) == "8\n9"


def test_slice_content_line_range(retriever):
    text = "\n".join(str(i) for i in range(10))
    # 1-indexed inclusive range "3:5" -> lines 3,4,5 -> values 2,3,4
    assert retriever.slice_content(text, lines="3:5") == "2\n3\n4"


def test_slice_content_open_ended_range(retriever):
    text = "\n".join(str(i) for i in range(10))
    # "8:" with no end runs to the last line -> values 7,8,9
    assert retriever.slice_content(text, lines="8:") == "7\n8\n9"


def test_grep_content_returns_matching_lines(retriever):
    text = "ok one\nFATAL boom\nok two\nFATAL crash"
    assert retriever.grep_content(text, "FATAL") == "FATAL boom\nFATAL crash"


def test_retrieve_roundtrip_via_main(retriever, tmp_path, capsys):
    handle = "ccr-feedface0001"
    (tmp_path / f"{handle}.txt").write_text("ok\nFATAL boom\nok\n", encoding="utf-8")
    argv = [handle, "--grep", "FATAL", "--archive-dir", str(tmp_path)]

    rc = retriever.main(argv)
    out = capsys.readouterr().out

    assert rc == 0
    assert "FATAL boom" in out
    assert "ok" not in out.split("FATAL boom")[0].strip()


def test_retrieve_head_slice_via_main(retriever, tmp_path, capsys):
    handle = "ccr-feedface0002"
    (tmp_path / f"{handle}.txt").write_text("a\nb\nc\nd\ne\n", encoding="utf-8")
    rc = retriever.main([handle, "--head", "2", "--archive-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert out.strip() == "a\nb"


def test_retrieve_full_via_main(retriever, tmp_path, capsys):
    handle = "ccr-feedface0003"
    (tmp_path / f"{handle}.txt").write_text("x\ny\nz", encoding="utf-8")
    rc = retriever.main([handle, "--archive-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert rc == 0
    assert out.strip() == "x\ny\nz"


def test_retrieve_missing_handle_returns_nonzero(retriever, tmp_path):
    rc = retriever.main(["ccr-missing", "--archive-dir", str(tmp_path)])
    assert rc != 0


# ---------------------------------------------------------------------------
# Regression coverage for PR #577 review findings (F1-F3)
# ---------------------------------------------------------------------------


def test_archive_large_output_handles_lone_surrogate(summarizer, tmp_path):
    """A lone surrogate must not crash the strict-UTF-8 archive write.

    UnicodeEncodeError is a ValueError, not an OSError, so it would escape
    the OSError fail-open guard. The write uses errors='replace' to match
    the handle hash, so the surrogate is archived instead of raising.
    """
    text = "start\n" + "\ud83d" + "\nend"  # lone high surrogate
    handle = summarizer.archive_large_output(text, tmp_path)
    archived = tmp_path / f"{handle}.txt"
    assert archived.is_file()
    # Round-trips through the same replace-on-error decoding retrieval uses.
    archived.read_text(encoding="utf-8", errors="replace")


def test_slice_content_tail_zero_returns_empty(retriever):
    """`--tail 0` returns zero lines, not the whole archive.

    `[-0:]` is `[0:]` (everything), the opposite of conserve's purpose.
    """
    text = "\n".join(str(i) for i in range(5))
    assert retriever.slice_content(text, tail=0) == ""


def test_slice_content_open_start_range(retriever):
    """`--lines :3` (open start) reads from the beginning through line 3."""
    text = "\n".join(str(i) for i in range(10))
    assert retriever.slice_content(text, lines=":3") == "0\n1\n2"


def test_slice_content_fully_open_range_returns_all(retriever):
    """`--lines :` (both bounds open) returns every line.

    Open start resolves to line 1 and open end to the last line, so a bare
    colon is the whole archive. Pinned so the open-start fix's empty-bound
    handling is documented behavior, not a silent surprise.
    """
    text = "\n".join(str(i) for i in range(5))
    assert retriever.slice_content(text, lines=":") == text


def test_retrieve_invalid_lines_returns_error(retriever, tmp_path):
    """A non-integer `--lines` bound is a clean error (exit 2).

    It must not surface an uncaught ValueError traceback.
    """
    handle = "ccr-feedface0010"
    (tmp_path / f"{handle}.txt").write_text("a\nb\nc\n", encoding="utf-8")
    rc = retriever.main([handle, "--lines", "abc", "--archive-dir", str(tmp_path)])
    assert rc == 2


def test_retrieve_invalid_grep_returns_error(retriever, tmp_path):
    """An invalid `--grep` regex is a clean error (exit 2).

    build_handle_note tells the model to pass --grep, so a malformed pattern is
    a reachable input; it must not raise an uncaught re.error traceback.
    """
    handle = "ccr-feedface0011"
    (tmp_path / f"{handle}.txt").write_text("a\nb\nc\n", encoding="utf-8")
    rc = retriever.main([handle, "--grep", "(", "--archive-dir", str(tmp_path)])
    assert rc == 2
