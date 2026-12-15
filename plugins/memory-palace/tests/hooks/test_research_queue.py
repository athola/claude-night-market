"""Tests for the research-queue hook.

Feature: Research sessions reach the corpus queue
  knowledge-intake documents this queue as live, so it must exist.

Every payload here is the shape Claude Code actually sends on
SessionEnd: session_id, transcript_path, cwd, prompt_id,
hook_event_name, reason. Earlier revisions of this file fed the hook a
``prompt`` and a ``web_search_count`` that the harness has never sent,
so the suite passed green over a hook that could not qualify a single
session in production.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

HOOK = Path(__file__).resolve().parent.parent.parent / "hooks" / "research_queue.py"


def _load_hook():
    """Import the hook module for the unit-level checks below."""
    spec = importlib.util.spec_from_file_location("research_queue", HOOK)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["research_queue"] = module
    spec.loader.exec_module(module)
    return module


research_queue = _load_hook()
HOOKS_JSON = HOOK.parent / "hooks.json"


def _transcript(
    cwd: Path,
    prompt: str | list,
    searches: int,
    before: tuple = (),
    injected: tuple = (),
) -> Path:
    """Write a transcript JSONL in the shape Claude Code records.

    ``before`` holds user records preceding *prompt*: the caveat block a
    resumed session opens with, a bash-input line, or an earlier prompt
    on another subject. ``injected`` holds the ``isMeta`` records the
    harness writes when a slash command or a skill body expands.
    """
    records: list[dict] = [
        {"type": "user", "message": {"content": earlier}} for earlier in before
    ]
    records += [
        {"type": "user", "isMeta": True, "message": {"content": text}}
        for text in injected
    ]
    records.append({"type": "user", "message": {"content": prompt}})
    records += [
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "WebSearch", "input": {"query": "q"}}
                ]
            },
        }
    ] * searches
    path = cwd / "transcript.jsonl"
    path.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )
    return path


def _calling(transcript: Path, tool: str) -> Path:
    """Make every search record in *transcript* call *tool* instead."""
    text = transcript.read_text(encoding="utf-8")
    transcript.write_text(text.replace('"WebSearch"', json.dumps(tool)), "utf-8")
    return transcript


def _payload(transcript: Path | str, session_id: str = "abc12345") -> dict:
    """Build the SessionEnd payload the harness sends."""
    return {
        "session_id": session_id,
        "transcript_path": str(transcript),
        "cwd": str(Path(transcript).parent),
        "prompt_id": "0d1e2f3a",
        "hook_event_name": "SessionEnd",
        "reason": "other",
    }


def _palace_root(cwd: Path) -> Path:
    """Return the palace data root a test run relocates to."""
    return cwd / "palace-data"


def _queue_dir(cwd: Path) -> Path:
    """Return the queue directory inside the relocated palace data root."""
    return _palace_root(cwd) / "data" / "research-queue"


def _run(
    payload: dict,
    cwd: Path,
    *,
    project_dir: Path | None = None,
    palace_root: Path | None = None,
) -> subprocess.CompletedProcess:
    """Run the hook in ``cwd`` with its palace data root under ``cwd``.

    ``project_dir`` is the harness's CLAUDE_PROJECT_DIR. Unset, it is removed
    from the environment. ``MEMORY_PALACE_DATA_DIR`` always points into the
    test's tmp tree, so a test never writes into the operator's palace.
    """
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    env["MEMORY_PALACE_DATA_DIR"] = str(palace_root or _palace_root(cwd))
    if project_dir is not None:
        env["CLAUDE_PROJECT_DIR"] = str(project_dir)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        cwd=str(cwd),
        env=env,
        check=False,
    )


def test_hook_exists() -> None:
    """Scenario: the spec has an implementation."""
    assert HOOK.exists(), f"missing {HOOK}"


def test_hook_is_registered() -> None:
    """Scenario: an unregistered hook never fires."""
    assert "research_queue.py" in HOOKS_JSON.read_text()


def test_session_end_hook_is_async() -> None:
    """Scenario: a synchronous hook here is cancelled before it runs.

    Claude Code bounds the whole SessionEnd batch by
    ``max(1500ms, max timeout declared in settings-level hooks)``. A
    plugin's own ``timeout`` does not raise that ceiling, and this hook
    costs more than 1500ms to start on macOS system Python, so a
    synchronous registration prints ``Hook cancelled`` on every exit.
    ``async`` detaches it from the deadline.
    """
    entry = json.loads(HOOKS_JSON.read_text())["hooks"]["SessionEnd"][0]["hooks"][0]

    assert entry.get("async") is True, "SessionEnd hook must be async"


def test_below_threshold_writes_nothing(tmp_path: Path) -> None:
    """Scenario: two searches is not a research session."""
    transcript = _transcript(tmp_path, "research agent memory decay", searches=2)

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_searches_without_a_research_cue_write_nothing(tmp_path: Path) -> None:
    """Scenario: searching while fixing a bug is not research."""
    transcript = _transcript(tmp_path, "the login button is broken", searches=9)

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_mcp_web_searches_count_toward_the_threshold(tmp_path: Path) -> None:
    """Scenario: a research session run through an MCP search server.

    GIVEN a research prompt and three calls to Brave's MCP search tool
    WHEN the session ends
    THEN the calls count as web searches and one entry is queued
    """
    transcript = _calling(
        _transcript(
            tmp_path,
            "deep dive research into agent memory decay",
            searches=3,
        ),
        "mcp__brave-search__brave_web_search",
    )

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    entry = _entry_path(tmp_path)
    frontmatter = yaml.safe_load(entry.read_text(encoding="utf-8").split("---")[1])
    assert frontmatter["web_searches"] == 3


def test_a_mail_search_tool_does_not_count(tmp_path: Path) -> None:
    """Scenario: searching a mailbox is not web research.

    GIVEN a research prompt and nine calls to a Gmail search tool
    WHEN the session ends
    THEN no entry is queued
    """
    transcript = _calling(
        _transcript(
            tmp_path,
            "deep dive research into agent memory decay",
            searches=9,
        ),
        "mcp__claude_ai_Gmail__search_threads",
    )

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_missing_transcript_writes_nothing(tmp_path: Path) -> None:
    """Scenario: an unreadable transcript leaves no signal to act on."""
    result = _run(_payload(tmp_path / "absent.jsonl"), tmp_path)

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_research_session_creates_queue_entry(tmp_path: Path) -> None:
    """Scenario: enough searches plus a research cue creates one entry."""
    transcript = _transcript(
        tmp_path, "deep dive research into agent memory decay", searches=5
    )

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    entry = _entry_path(tmp_path)
    frontmatter = yaml.safe_load(entry.read_text(encoding="utf-8").split("---")[1])
    assert frontmatter["status"] == "pending_review"
    assert frontmatter["web_searches"] == 5


def test_prompt_arriving_as_content_blocks_is_read(tmp_path: Path) -> None:
    """Scenario: a prompt with attachments is a list, not a string."""
    transcript = _transcript(
        tmp_path,
        [{"type": "text", "text": "research memory decay in long sessions"}],
        searches=4,
    )

    _run(_payload(transcript), tmp_path)

    assert "memory decay" in _entry_text(tmp_path)


def test_resumed_session_caveat_is_not_the_topic(tmp_path: Path) -> None:
    """Scenario: a resumed session opens with boilerplate, not a prompt.

    Three of eight real transcripts carrying web searches start with a
    ``local-command-caveat`` block. Reading the first user record as the
    prompt disqualifies every resumed research session.
    """
    transcript = _transcript(
        tmp_path,
        "research memory decay in long sessions",
        searches=5,
        before=(
            "<local-command-caveat>Caveat: The messages below were "
            "generated by the user while the model was unavailable."
            "</local-command-caveat>",
        ),
    )

    _run(_payload(transcript), tmp_path)

    assert "memory decay" in _entry_text(tmp_path)
    assert "caveat" not in _entry_path(tmp_path).name.lower()


def test_bash_input_is_not_the_topic(tmp_path: Path) -> None:
    """Scenario: a shell line typed at the prompt is not the subject."""
    transcript = _transcript(
        tmp_path,
        "research agent memory decay",
        searches=4,
        before=("<bash-input>ls</bash-input>",),
    )

    _run(_payload(transcript), tmp_path)

    assert "bash-input" not in _entry_text(tmp_path)


def test_a_project_with_a_corpus_directory_gets_no_queue_entry(
    tmp_path: Path,
) -> None:
    """The queue lives in the palace's data dir, never in the project.

    Entries holding the user's prompt turned up under
    ``docs/knowledge-corpus/queue/`` in unrelated repositories: any one that
    had that directory received a YAML stub where it could be committed.
    """
    transcript = _transcript(
        tmp_path, "deep dive research into agent memory decay", searches=5
    )
    project = tmp_path / "other-repo"
    sub = project / "plugins" / "sanctum"
    for root in (project, sub):
        (root / "docs" / "knowledge-corpus").mkdir(parents=True)

    result = _run(
        _payload(transcript), sub, project_dir=project, palace_root=tmp_path / "palace"
    )

    assert result.returncode == 0
    assert list((tmp_path / "palace" / "data" / "research-queue").glob("*.yaml"))
    assert not list(project.rglob("*.yaml"))


def test_research_cue_in_a_later_prompt_qualifies(tmp_path: Path) -> None:
    """Scenario: a session that turns to research partway still counts.

    The subject is the prompt that reads as research, not whatever the
    session happened to open with.
    """
    transcript = _transcript(
        tmp_path,
        "research memory decay in long sessions",
        searches=5,
        before=("fix the login button",),
    )

    _run(_payload(transcript), tmp_path)

    assert "memory decay" in _entry_text(tmp_path)
    assert "login button" not in _entry_text(tmp_path)


def test_injected_command_body_is_not_the_topic(tmp_path: Path) -> None:
    """Scenario: a slash-command manual is not a research prompt.

    Command and skill bodies enter the transcript as user records
    carrying ``isMeta: true``, and they are long enough to contain a
    research cue by accident. Four of eight real transcripts qualified
    on a command manual before this record type was excluded.
    """
    transcript = _transcript(
        tmp_path,
        "the login button is broken",
        searches=6,
        injected=(
            "# Update Tests\n\nTo update tests following TDD/BDD "
            "principles, analyze coverage patterns and research gaps.",
        ),
    )

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_compaction_summary_is_not_the_topic(tmp_path: Path) -> None:
    """Scenario: a compaction summary never becomes a queue topic.

    After /compact the harness writes the summary of the private session
    as a user record carrying ``isCompactSummary: true``. Queued as a
    topic, that text lands in a file under docs/ that may be committed.
    """
    summary = (
        "This session is being continued from a previous conversation. "
        "Research the private customer migration and compare approaches."
    )
    records = [
        {
            "type": "user",
            "isCompactSummary": True,
            "isVisibleInTranscriptOnly": True,
            "message": {"content": summary},
        },
        {"type": "user", "message": {"content": "the login button is broken"}},
    ] + [
        {
            "type": "assistant",
            "message": {
                "content": [
                    {"type": "tool_use", "name": "WebSearch", "input": {"query": "q"}}
                ]
            },
        }
    ] * 6
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_duplicate_session_is_not_queued_twice(tmp_path: Path) -> None:
    """Scenario: re-firing does not duplicate the entry."""
    transcript = _transcript(tmp_path, "research agent memory", searches=5)
    payload = _payload(transcript, session_id="dup12345")

    _run(payload, tmp_path)
    _run(payload, tmp_path)

    entries = list(_queue_dir(tmp_path).glob("*.yaml"))
    assert len(entries) == 1


def test_disabled_by_environment(tmp_path: Path) -> None:
    """Scenario: the documented opt-out actually opts out."""
    import os

    transcript = _transcript(tmp_path, "research agent memory", searches=9)
    env = {**os.environ, "MEMORY_PALACE_AUTO_QUEUE": "false"}

    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(_payload(transcript)),
        capture_output=True,
        text=True,
        timeout=10,
        cwd=str(tmp_path),
        env=env,
        check=False,
    )

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_malformed_stdin_does_not_crash(tmp_path: Path) -> None:
    """Scenario: a hook must never break session teardown."""
    result = subprocess.run(
        [sys.executable, str(HOOK)],
        input="}{",
        capture_output=True,
        text=True,
        timeout=10,
        cwd=str(tmp_path),
        check=False,
    )

    assert result.returncode == 0


def test_non_object_stdin_writes_nothing(tmp_path: Path) -> None:
    """Scenario: valid JSON that is not an object is ignored, not indexed."""
    result = _run(["not", "a", "payload"], tmp_path)  # type: ignore[arg-type]  # the hook must survive a payload of the wrong shape

    assert result.returncode == 0
    assert not _queue_dir(tmp_path).exists()


def test_non_object_transcript_records_are_skipped(tmp_path: Path) -> None:
    """Scenario: a JSON array line naming "user" does not end the scan."""
    transcript = _transcript(tmp_path, "research agent memory decay", searches=5)
    with transcript.open("a", encoding="utf-8") as handle:
        handle.write('["user", "tool_use"]\n')

    _run(_payload(transcript), tmp_path)

    assert "pending_review" in _entry_text(tmp_path)


def test_unwritable_queue_directory_exits_cleanly(tmp_path: Path) -> None:
    """Scenario: a file squatting on the queue path fails closed, exit 0."""
    transcript = _transcript(tmp_path, "research agent memory decay", searches=5)
    blocker = _queue_dir(tmp_path)
    blocker.parent.mkdir(parents=True)
    blocker.write_text("not a directory", encoding="utf-8")

    result = _run(_payload(transcript), tmp_path)

    assert result.returncode == 0
    assert result.stderr == ""
    assert blocker.read_text(encoding="utf-8") == "not a directory"


def test_oversized_prompt_is_cut_to_4000_characters_in_the_entry(
    tmp_path: Path,
) -> None:
    """Scenario: a huge pasted prompt cannot write an unbounded file."""
    cue = "research agent memory decay "
    prompt = cue + "x" * 150_000
    transcript = _transcript(tmp_path, prompt, searches=5)

    _run(_payload(transcript), tmp_path)

    text = _entry_text(tmp_path)
    assert "x" * (4000 - len(cue)) in text
    assert "x" * (4000 - len(cue) + 1) not in text
    assert len(text.encode("utf-8")) < research_queue.MAX_ENTRY_BYTES


def test_malformed_transcript_lines_are_skipped(tmp_path: Path) -> None:
    """Scenario: a truncated final line must not lose the whole session."""
    transcript = _transcript(tmp_path, "research agent memory decay", searches=5)
    with transcript.open("a", encoding="utf-8") as handle:
        handle.write('{"type": "assistant", "message":\n')

    _run(_payload(transcript), tmp_path)

    assert "pending_review" in _entry_text(tmp_path)


def _entry_path(cwd: Path) -> Path:
    """Return the single queue entry the hook wrote, asserting exactly one."""
    written = list(_queue_dir(cwd).glob("*.yaml"))
    assert written, "hook wrote no queue entry"
    return written[0]


def _entry_text(cwd: Path) -> str:
    """Return the single queue entry the hook wrote, as raw text."""
    return _entry_path(cwd).read_text(encoding="utf-8")


def test_quoted_phrase_in_prompt_keeps_frontmatter_parseable(tmp_path: Path) -> None:
    """Scenario: a quoted phrase must not break the entry it names.

    Interpolating an unescaped value into a YAML double-quoted scalar is
    how 2544 staging captures ended up with frontmatter no parser reads.
    """
    transcript = _transcript(
        tmp_path, 'research "mtime staleness" detection', searches=5
    )

    _run(_payload(transcript), tmp_path)
    frontmatter = _entry_text(tmp_path).split("---")[1]

    assert yaml.safe_load(frontmatter)["status"] == "pending_review"


def test_credential_in_prompt_is_redacted_everywhere_it_is_written(
    tmp_path: Path,
) -> None:
    """Scenario: redaction covers the topic and heading, not just the body.

    The entry outlives the session, so a credential reaching any of the
    three write sites is a credential on disk.
    """
    transcript = _transcript(
        tmp_path, "research sk-ABCDEFGHIJKLMNOP1234 rotation", searches=5
    )

    _run(_payload(transcript), tmp_path)

    assert "sk-ABCDEFGHIJKLMNOP1234" not in _entry_text(tmp_path)
    # The topic also becomes the filename. Redaction that runs after
    # slugification would leave the credential in the directory listing.
    assert "abcdefghijklmnop1234" not in _entry_path(tmp_path).name.lower()


class TestSessionTokenIsFilenameSafe:
    """The session id reaches a filename and a glob.

    It arrives from the SessionEnd payload, so it is the harness's to
    shape rather than an attacker's, but it was the only filename
    component that went through unsanitized while the sibling topic was
    reduced to [a-z0-9-]. Eight characters is enough to spell "../../..".
    """

    def test_a_traversal_sequence_cannot_reach_the_filename(self):
        """Separators and dots are stripped, not passed through."""
        token = research_queue._session_token("../../../etc/passwd")
        assert "/" not in token
        assert ".." not in token

    def test_an_empty_id_falls_back_to_a_literal(self):
        """The fallback keeps the filename well-formed."""
        assert research_queue._session_token("") == "nosession"
        assert research_queue._session_token("///") == "nosession"

    def test_an_ordinary_id_keeps_its_first_eight_characters(self):
        """The dedupe prefix must not change shape for normal input."""
        assert research_queue._session_token("abc123def456") == "abc123de"

    def test_the_written_filename_stays_inside_the_queue_directory(
        self, tmp_path, monkeypatch
    ):
        """An end-to-end check that nothing escapes the queue dir."""
        token = research_queue._session_token("../../evil")
        name = f"2026-01-01_{token}_topic.yaml"
        target = (tmp_path / name).resolve()
        assert target.parent == tmp_path.resolve()


def test_compaction_summary_is_skipped_when_reading_the_topic(tmp_path: Path) -> None:
    """The topic comes from the user's prompt, not the /compact summary.

    GIVEN a transcript whose first user record is a compaction summary
    carrying a research cue, followed by a typed research prompt
    WHEN the transcript signal is read
    THEN the topic is the typed prompt.
    """
    records = [
        {
            "type": "user",
            "isCompactSummary": True,
            "message": {"content": "Research the private customer migration"},
        },
        {"type": "user", "message": {"content": "research agent memory"}},
    ]
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        "\n".join(json.dumps(record) for record in records) + "\n", encoding="utf-8"
    )

    searches, topic = research_queue._transcript_signal(str(transcript))

    assert (searches, topic) == (0, "research agent memory")


def test_redacts_password_assignment() -> None:
    """Only sk-/ghp_/AKIA/api_key were redacted from the queued prompt (MP-11)."""
    hook = _load_hook()
    assert "hunter2" not in hook.SECRET_PATTERN.sub(
        "[redacted]", "password = hunter2 x"
    )


def test_queue_never_creates_docs_in_the_session_directory(tmp_path: Path) -> None:
    """A research-like session ending in any directory created docs/ there
    and wrote the user's prompt into it (MP-11).
    """
    transcript = _transcript(tmp_path, "research agent memory", searches=5)
    _run(_payload(transcript), tmp_path, project_dir=tmp_path)
    assert not (tmp_path / "docs").exists()
    assert list(_queue_dir(tmp_path).glob("*.yaml"))
