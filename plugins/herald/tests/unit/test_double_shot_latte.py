"""Behavior tests for the Double Shot Latte Stop-hook continuation judge.

These tests encode the three defects the reimplementation fixes:

1. Input keyhole -- the judge must find the assistant's closing message even
   when many tool-result lines follow it in the transcript.
2. Cross-platform state -- throttling must use the OS temp dir, never /tmp
   literally, and tolerate a missing/corrupt state file.
3. Stop-by-default bias -- a completed or question-ending turn must allow the
   stop; only an explicit next-action statement continues.
"""

from __future__ import annotations

import io
import json
import os
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parents[2] / "hooks"
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

import double_shot_latte as dsl  # noqa: E402 - sys.path adjusted above


def _assistant_line(text: str) -> str:
    """Build a transcript JSONL line for an assistant text message."""
    return json.dumps(
        {
            "type": "assistant",
            "message": {
                "role": "assistant",
                "content": [{"type": "text", "text": text}],
            },
        }
    )


def _tool_result_line(payload: str) -> str:
    """Build a transcript JSONL line for a user/tool-result message."""
    block = {"type": "tool_result", "content": payload}
    return json.dumps({"type": "user", "message": {"role": "user", "content": [block]}})


class TestExtractLastAssistantText:
    """Feature: recover the assistant's closing message from a transcript.

    As the continuation judge
    I want the assistant's last *text* message regardless of trailing tool rows
    So that a finished turn is never misread as incomplete (defect #1).
    """

    @pytest.mark.unit
    def test_finds_assistant_text_behind_many_tool_lines(self):
        """
        Scenario: closing message is buried behind tool results
        Given an assistant message followed by 10 tool-result lines
        When the last assistant text is extracted
        Then the assistant's message is returned, not a tool line
        """
        lines = [_assistant_line("All done. Working tree is clean.")]
        lines += [_tool_result_line(f"output chunk {i}") for i in range(10)]
        transcript = "\n".join(lines)

        assert (
            dsl.extract_last_assistant_text(transcript)
            == "All done. Working tree is clean."
        )

    @pytest.mark.unit
    def test_returns_most_recent_assistant_message(self):
        """
        Scenario: multiple assistant turns
        Given two assistant messages in order
        When extracted
        Then the later one wins
        """
        transcript = "\n".join(
            [
                _assistant_line("first"),
                _tool_result_line("x"),
                _assistant_line("second"),
            ]
        )
        assert dsl.extract_last_assistant_text(transcript) == "second"

    @pytest.mark.unit
    def test_skips_malformed_lines(self):
        """
        Scenario: corrupt JSONL rows
        Given a transcript with a non-JSON line after the assistant message
        When extracted
        Then the malformed line is skipped and the assistant text is returned
        """
        transcript = "\n".join(
            [_assistant_line("kept"), "{not json", "   ", _tool_result_line("y")]
        )
        assert dsl.extract_last_assistant_text(transcript) == "kept"

    @pytest.mark.unit
    def test_handles_plain_string_content(self):
        """
        Scenario: alternate schema with string content
        Given an assistant entry whose content is a plain string
        When extracted
        Then the string is returned
        """
        line = json.dumps({"role": "assistant", "content": "plain text reply"})
        assert dsl.extract_last_assistant_text(line) == "plain text reply"

    @pytest.mark.unit
    def test_empty_transcript_returns_empty(self):
        """
        Scenario: no assistant content
        Given an empty transcript
        When extracted
        Then an empty string is returned
        """
        assert dsl.extract_last_assistant_text("") == ""

    @pytest.mark.unit
    def test_non_object_lines_and_non_text_blocks_are_skipped(self):
        """
        Scenario: transcript rows the judge cannot use
        Given a JSON array row, an assistant row with no content, and an
            assistant row whose blocks are tool calls, strings and non-text
        When extracted
        Then the earlier usable assistant text is returned
        """
        transcript = "\n".join(
            [
                _assistant_line("usable"),
                json.dumps(
                    {
                        "role": "assistant",
                        "content": [
                            "bare string",
                            {"type": "tool_use", "name": "Bash"},
                            {"type": "text", "text": 42},
                        ],
                    }
                ),
                json.dumps({"type": "assistant"}),
                json.dumps({"role": "assistant", "content": {"type": "text"}}),
                json.dumps(["not", "an", "object"]),
            ]
        )
        assert dsl.extract_last_assistant_text(transcript) == "usable"


class TestClassify:
    """Feature: decide continue vs stop with a stop-by-default bias (defect #3).

    As the continuation judge
    I want to continue only on explicit next-action intent
    So that completed work is not nagged with false 'keep going' prompts.
    """

    @pytest.mark.unit
    def test_completion_statement_stops(self):
        """Given a completion summary, when classified, then stop."""
        should, _ = dsl.classify("The task is complete and pushed. Nothing left to do.")
        assert should is False

    @pytest.mark.unit
    def test_question_ending_stops(self):
        """Given a turn ending in a question, when classified, then stop."""
        should, _ = dsl.classify("I can take either path. Which option do you prefer?")
        assert should is False

    @pytest.mark.unit
    def test_await_phrase_stops(self):
        """Given an offer awaiting input, when classified, then stop."""
        should, _ = dsl.classify("I fixed the bug. Let me know if you want tests too.")
        assert should is False

    @pytest.mark.unit
    def test_explicit_next_action_continues(self):
        """Given explicit next-action intent, when classified, then continue."""
        should, _ = dsl.classify(
            "I committed the fix. Next, I'll add the regression test and push."
        )
        assert should is True

    @pytest.mark.unit
    def test_now_ill_continues(self):
        """Given a 'now I'll' statement, when classified, then continue."""
        should, _ = dsl.classify("Now I'll run the full suite to confirm.")
        assert should is True

    @pytest.mark.unit
    def test_empty_text_stops(self):
        """Given no text, when classified, then stop."""
        should, _ = dsl.classify("   ")
        assert should is False

    @pytest.mark.unit
    def test_neutral_text_falls_through_to_stop(self):
        """
        Scenario: a turn with neither completion, question, nor next-action
        Given prose that matches no continuation or completion pattern
        When classified
        Then the stop-by-default fall-through wins (defect #3 guard)

        This guards the final ``return False`` specifically: completion and
        question turns are caught by earlier branches, so only neutral text
        exercises the default. Flipping the default to continue breaks this.
        """
        should, reason = dsl.classify(
            "I looked at the file and the configuration values are reasonable."
        )
        assert should is False
        assert "defaulting to stop" in reason

    @pytest.mark.unit
    def test_early_next_with_trailing_completion_stops(self):
        """
        Scenario: a long turn that mentions 'next' early but ends complete
        Given text whose tail is a completion, not an intent
        When classified
        Then the trailing completion wins (tail window), so stop
        """
        text = (
            "Next I considered several approaches. "
            + ("padding. " * 200)
            + "Everything is done and verified clean."
        )
        should, _ = dsl.classify(text)
        assert should is False


class TestThrottleCrossPlatform:
    """Feature: throttle state lives in the OS temp dir, not literal /tmp.

    This is defect #2: the original hardcoded ``/tmp``, invalid on Windows.
    """

    @pytest.mark.unit
    def test_throttle_path_uses_system_tempdir(self, tmp_path, monkeypatch):
        """
        Scenario: temp dir resolution
        Given a custom temp dir
        When a throttle path is built
        Then it is rooted in that temp dir (portable), not hardcoded /tmp
        """
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        path = dsl._throttle_path("sess/with:bad*chars")
        assert path.parent == tmp_path
        assert "/" not in path.name and ":" not in path.name and "*" not in path.name

    @pytest.mark.unit
    def test_read_throttle_tolerates_missing_file(self, tmp_path):
        """Given no state file, when read, then a zeroed tuple is returned."""
        assert dsl._read_throttle(tmp_path / "nope.json") == (0, 0.0)

    @pytest.mark.unit
    def test_read_throttle_tolerates_corrupt_file(self, tmp_path):
        """Given a corrupt state file, when read, then a zeroed tuple."""
        p = tmp_path / "corrupt.json"
        p.write_text("{ not json", encoding="utf-8")
        assert dsl._read_throttle(p) == (0, 0.0)

    @pytest.mark.unit
    def test_write_then_read_roundtrips(self, tmp_path):
        """Given a written state, when read back, then values match."""
        p = tmp_path / "state.json"
        dsl._write_throttle(p, 2, 1234.5)
        assert dsl._read_throttle(p) == (2, 1234.5)


class TestThrottleWritesAreAtomic:
    """Feature: a failed throttle write leaves the previous count standing.

    As the runaway-loop guard
    I want the count to survive an interrupted write
    So that a truncated file cannot reset the count to zero, which is
    the direction that disables the guard.

    `_read_throttle` returns (0, 0.0) for every failure including a
    truncated file, so an in-place truncating write had a window where
    a crash silently re-armed an exhausted throttle.
    """

    @pytest.mark.unit
    def test_a_failed_write_leaves_the_previous_count_intact(
        self, tmp_path, monkeypatch
    ):
        """
        Scenario: the rename fails part way through a write
        Given a throttle file holding a count of 3
        When the replace step raises
        Then the original bytes are unchanged
        """
        path = tmp_path / "state.json"
        dsl._write_throttle(path, 3, 1000.0)
        before = path.read_bytes()

        monkeypatch.setattr(
            dsl.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("boom"))
        )
        dsl._write_throttle(path, 4, 2000.0)

        assert path.read_bytes() == before
        assert dsl._read_throttle(path) == (3, 1000.0)

    @pytest.mark.unit
    def test_a_failed_write_leaves_no_partial_file_behind(self, tmp_path, monkeypatch):
        """
        Scenario: the temp file is cleaned up when the rename fails
        Then the directory holds only the throttle file itself
        """
        path = tmp_path / "state.json"
        dsl._write_throttle(path, 3, 1000.0)

        monkeypatch.setattr(
            dsl.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("boom"))
        )
        dsl._write_throttle(path, 4, 2000.0)

        assert sorted(p.name for p in tmp_path.iterdir()) == ["state.json"]

    @pytest.mark.unit
    def test_the_write_goes_through_replace(self, tmp_path, monkeypatch):
        """
        Scenario: the write is a rename, not a truncate in place
        Then os.replace is called once with the throttle file as target
        """
        path = tmp_path / "state.json"
        calls = []
        real_replace = dsl.os.replace

        def recording(src, dst):
            calls.append((str(src), str(dst)))
            return real_replace(src, dst)

        monkeypatch.setattr(dsl.os, "replace", recording)
        dsl._write_throttle(path, 1, 5.0)

        assert len(calls) == 1
        assert calls[0][1] == str(path)
        assert dsl._read_throttle(path) == (1, 5.0)

    @pytest.mark.unit
    def test_a_failed_write_reports_the_path_on_stderr_and_returns_false(
        self, tmp_path, monkeypatch, capsys
    ):
        """
        Scenario: the throttle count cannot be persisted
        When the replace step raises
        Then the writer returns False and names the path on stderr
        """
        path = tmp_path / "state.json"
        monkeypatch.setattr(
            dsl.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("boom"))
        )

        assert dsl._write_throttle(path, 1, 5.0) is False
        err = capsys.readouterr().err
        assert str(path) in err
        assert "boom" in err

    @pytest.mark.unit
    def test_a_successful_write_returns_true(self, tmp_path):
        """Given a writable temp dir, when the count is written, then True."""
        assert dsl._write_throttle(tmp_path / "state.json", 1, 5.0) is True


class TestDecide:
    """Feature: end-to-end Stop decision with recursion guard and throttling."""

    @pytest.mark.unit
    def test_judge_mode_short_circuits(self, monkeypatch):
        """Given JUDGE mode, when deciding, then approve (prevents recursion)."""
        monkeypatch.setenv(dsl.JUDGE_MODE_ENV, "true")
        out = dsl.decide({}, now=1000.0)
        assert out.get("decision") is None

    @pytest.mark.unit
    def test_missing_transcript_approves(self, monkeypatch):
        """Given no transcript path, when deciding, then approve the stop."""
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        out = dsl.decide({"session_id": "s1"}, now=1000.0)
        assert out.get("decision") is None

    @pytest.mark.unit
    def test_completed_turn_approves(self, tmp_path, monkeypatch):
        """
        Scenario: the exact failure that misfired on us
        Given a transcript whose last assistant message reports completion,
              followed by tool-result lines
        When deciding
        Then the stop is approved (no false continue)
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        closing = "All four updated. The task is complete and verified."
        lines = [_assistant_line(closing)]
        lines += [_tool_result_line(f"chunk {i}") for i in range(6)]
        transcript.write_text("\n".join(lines), encoding="utf-8")

        out = dsl.decide(
            {"session_id": "s1", "transcript_path": str(transcript)}, now=1000.0
        )
        assert out.get("decision") is None

    @pytest.mark.unit
    def test_continuing_turn_blocks(self, tmp_path, monkeypatch):
        """Given an explicit next-action turn, when deciding, then block (continue)."""
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        out = dsl.decide(
            {"session_id": "s2", "transcript_path": str(transcript)}, now=1000.0
        )
        assert out["decision"] == "block"

    @pytest.mark.unit
    def test_continuing_turn_approves_when_the_count_cannot_be_persisted(
        self, tmp_path, monkeypatch
    ):
        """
        Scenario: every throttle write fails (full or foreign-owned temp file)
        Given a turn that would otherwise continue
        When the throttle count cannot be written
        Then the stop is approved, because an uncounted guard never trips
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        monkeypatch.setattr(
            dsl.os, "replace", lambda *a, **k: (_ for _ in ()).throw(OSError("boom"))
        )
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        out = dsl.decide(
            {"session_id": "s2", "transcript_path": str(transcript)}, now=1000.0
        )
        assert out.get("decision") is None

    @pytest.mark.unit
    def test_llm_not_consulted_on_confident_verdict(self, tmp_path, monkeypatch):
        """
        Scenario: the optional LLM second shot must not override a confident verdict
        Given a transcript whose last message confidently reports completion
        And the LLM second shot is enabled
        When deciding
        Then the deterministic STOP stands and the LLM is never consulted
              (H2: the second shot is a tiebreaker for ambiguous turns only)
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setenv("DOUBLE_SHOT_LATTE_LLM", "1")
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        calls: list[str] = []
        monkeypatch.setattr(
            dsl, "_llm_second_shot", lambda text: (calls.append(text), (True, "x"))[1]
        )
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("The task is complete and verified. Nothing left to do."),
            encoding="utf-8",
        )

        out = dsl.decide(
            {"session_id": "c1", "transcript_path": str(transcript)}, now=1000.0
        )
        assert out.get("decision") is None
        assert calls == []

    @pytest.mark.unit
    def test_llm_consulted_on_ambiguous_verdict(self, tmp_path, monkeypatch):
        """
        Scenario: an ambiguous (default fall-through) turn may defer to the LLM
        Given a neutral transcript that matches no continuation/completion signal
        And the LLM second shot is enabled and returns 'continue'
        When deciding
        Then the LLM is consulted and its verdict is used (block)
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setenv("DOUBLE_SHOT_LATTE_LLM", "1")
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        calls: list[str] = []
        monkeypatch.setattr(
            dsl,
            "_llm_second_shot",
            lambda text: (calls.append(text), (True, "llm: keep going"))[1],
        )
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("I reviewed the configuration values in the file."),
            encoding="utf-8",
        )

        out = dsl.decide(
            {"session_id": "c2", "transcript_path": str(transcript)}, now=1000.0
        )
        assert out["decision"] == "block"
        assert calls != []

    @pytest.mark.unit
    def test_throttle_prompts_user_after_max(self, tmp_path, monkeypatch):
        """
        Scenario: cap reached -> hand back to the user with a prompt
        Given the throttle already at MAX within the window
        When deciding on an otherwise-continue turn with stop_hook_active
        Then the stop is approved and the reason prompts the user to continue,
              naming the limit that was hit (legitimate long runs can resume)
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Now I'll keep going forever."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("s3")
        dsl._write_throttle(throttle, dsl.MAX_CONTINUATIONS, 1000.0)

        out = dsl.decide(
            {
                "session_id": "s3",
                "transcript_path": str(transcript),
                "stop_hook_active": True,
            },
            now=1001.0,
        )
        assert out.get("decision") is None
        # The message must prompt the user (not just announce a hard stop) and
        # name the concrete limit that tripped, so the user knows why it paused.
        assert "continue" in out["reason"].lower()
        assert str(dsl.MAX_CONTINUATIONS) in out["reason"]

    @pytest.mark.unit
    def test_max_continuations_is_ten(self):
        """
        Scenario: the auto-continue budget is raised from 3 to 10
        Given the configured continuation cap
        When read
        Then it is 10 (longer autonomous runs are allowed before a check-in)
        """
        assert dsl.MAX_CONTINUATIONS == 10

    @pytest.mark.unit
    def test_below_new_limit_still_continues(self, tmp_path, monkeypatch):
        """
        Scenario: the cap genuinely moved, not just relabeled
        Given the throttle one short of MAX within the window (would have tripped
              the old cap of 3)
        When deciding on an explicit next-action turn with stop_hook_active
        Then the turn still blocks (continue), proving the budget is now larger
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("s9")
        dsl._write_throttle(throttle, dsl.MAX_CONTINUATIONS - 1, 1000.0)

        out = dsl.decide(
            {
                "session_id": "s9",
                "transcript_path": str(transcript),
                "stop_hook_active": True,
            },
            now=1001.0,
        )
        assert out["decision"] == "block"

    @pytest.mark.unit
    def test_cap_clears_throttle_for_fresh_window(self, tmp_path, monkeypatch):
        """
        Scenario: after the prompt, a user who continues gets a fresh budget
        Given the throttle at MAX within the window
        When the cap forces a stop
        Then the throttle file is cleared, so re-engaging starts a new count
              rather than instantly re-tripping the cap
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Now I'll keep going forever."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("s10")
        dsl._write_throttle(throttle, dsl.MAX_CONTINUATIONS, 1000.0)

        dsl.decide(
            {
                "session_id": "s10",
                "transcript_path": str(transcript),
                "stop_hook_active": True,
            },
            now=1001.0,
        )
        assert not throttle.exists()

    @pytest.mark.unit
    def test_cap_ignored_when_not_stop_hook_active(self, tmp_path, monkeypatch):
        """
        Scenario: the cap is a re-entrancy guard, not a global counter
        Given the throttle already at MAX within the window
        And this is a fresh stop (stop_hook_active is absent/false)
        When deciding on an explicit next-action turn
        Then the cap does NOT fire and the turn continues (block)

        Invariant: the continuation cap is gated on ``stop_hook_active`` so it
        only restrains the harness's own re-entrant Stop loop. Dropping that
        gate would turn it into a global "10 continuations ever" counter and
        flip this turn to approve -- which is what this test forbids.
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("s11")
        dsl._write_throttle(throttle, dsl.MAX_CONTINUATIONS, 1000.0)

        out = dsl.decide(
            {"session_id": "s11", "transcript_path": str(transcript)},
            now=1001.0,
        )
        assert out["decision"] == "block"

    @pytest.mark.unit
    def test_cap_ignored_when_window_expired(self, tmp_path, monkeypatch):
        """
        Scenario: a stale max-count does not force a stop
        Given the throttle at MAX but last updated before the window elapsed
        When deciding on an explicit next-action turn with stop_hook_active
        Then the cap does NOT fire (out-of-window) and the turn continues

        Invariant: an old, abandoned count never forces a stop on a resumed
        session. A resumed session's first Stop arrives with
        ``stop_hook_active`` false, which starts a new chain. (Before HER-1
        this was a time window, which also let slow loops run unbounded.)
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("s12")
        dsl._write_throttle(throttle, dsl.MAX_CONTINUATIONS, 1000.0)
        # Long after the old count was written.
        stale_now = 1000.0 + 301.0

        out = dsl.decide(
            {
                "session_id": "s12",
                "transcript_path": str(transcript),
                "stop_hook_active": False,
            },
            now=stale_now,
        )
        assert out["decision"] == "block"

    @pytest.mark.unit
    def test_cap_fires_for_a_loop_continuing_every_two_minutes(
        self, tmp_path, monkeypatch
    ):
        """
        Scenario: a runaway loop spaced inside the window
        Given CONTINUE decisions 120 s apart, each gap under the 300 s window
        When MAX_CONTINUATIONS of them have been counted
        Then the next stop_hook_active turn hits the cap and approves the stop

        Invariant: the count resets only when the user starts a turn. A
        sliding window would hold at most 3 decisions spaced 120 s
        apart, never reach the cap, and let this loop spin unbounded.
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.delenv(dsl.MAX_CONTINUATIONS_ENV, raising=False)
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        event = {
            "session_id": "s13",
            "transcript_path": str(transcript),
            "stop_hook_active": True,
        }

        decisions = [
            dsl.decide(event, now=1000.0 + 120.0 * turn).get("decision")
            for turn in range(dsl.MAX_CONTINUATIONS + 1)
        ]

        assert decisions[:-1] == ["block"] * dsl.MAX_CONTINUATIONS
        assert decisions[-1] is None


class TestLlmTimeoutBudget:
    """Feature: the LLM second shot must finish within the hook's time budget.

    H1: the Stop hook is registered in hooks.json with a wall-clock timeout.
    If the LLM subprocess is allowed to run longer than that, the harness kills
    the whole hook before it can print any decision -- so the LLM timeout must
    be strictly less than the registered hook timeout, with margin for startup.
    """

    @pytest.mark.unit
    def test_llm_timeout_fits_within_hook_timeout(self):
        """
        Scenario: cross-component timeout consistency
        Given the hook timeout registered in hooks.json
        When compared to LLM_TIMEOUT_SECONDS
        Then the LLM timeout is strictly smaller, leaving margin to emit output
        """
        hooks_json = json.loads((HOOKS_DIR / "hooks.json").read_text(encoding="utf-8"))
        hook_timeout = hooks_json["hooks"]["Stop"][0]["hooks"][0]["timeout"]
        assert dsl.LLM_TIMEOUT_SECONDS < hook_timeout


class TestHookRegistrationPortable:
    """Feature: the hook is registered in a way that runs on every platform.

    H3: ``python3`` is frequently absent on native Windows (the launcher is
    ``py`` and ``python3.exe`` ships only with the Store build). Invoking the
    script directly lets the shebang drive it on Unix and the ``.py`` file
    association (``py`` launcher) drive it on Windows.
    """

    @pytest.mark.unit
    def test_command_does_not_hardcode_python3(self):
        """
        Scenario: portable hook invocation
        Given the registered Stop hook command
        When inspected
        Then it invokes the script directly, not via a hardcoded 'python3'
        """
        hooks_json = json.loads((HOOKS_DIR / "hooks.json").read_text(encoding="utf-8"))
        cmd = hooks_json["hooks"]["Stop"][0]["hooks"][0]["command"]
        assert not cmd.startswith("python3 ")
        assert not cmd.startswith("python ")
        assert cmd.replace('"', "").endswith("double_shot_latte.py")

    @pytest.mark.unit
    def test_script_has_python_shebang(self):
        """
        Scenario: direct invocation precondition
        Given the hook script
        When its first line is read
        Then it carries a python shebang (and is executable off Windows)
        """
        script = HOOKS_DIR / "double_shot_latte.py"
        first_line = script.read_text(encoding="utf-8").splitlines()[0]
        assert first_line.startswith("#!") and "python" in first_line
        if sys.platform != "win32":
            assert os.access(script, os.X_OK)


class TestThrottleSweep:
    """Feature: abandoned-session throttle files are eventually reclaimed.

    H4: a session that keeps continuing and is then closed without a final
    stop leaves its per-session throttle file in the temp dir. A best-effort
    sweep removes files older than the TTL so the temp dir does not accumulate
    orphans across sessions.
    """

    @pytest.mark.unit
    def test_sweep_removes_stale_keeps_fresh(self, tmp_path, monkeypatch):
        """
        Scenario: orphan reclamation
        Given one throttle file aged past the TTL and one recent file
        When the sweep runs
        Then the stale file is removed and the fresh file is kept
        """
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        now = 1_000_000.0
        stale = dsl._throttle_path("abandoned")
        fresh = dsl._throttle_path("active")
        dsl._write_throttle(stale, 2, now)
        dsl._write_throttle(fresh, 1, now)
        aged = now - dsl.THROTTLE_TTL_SECONDS - 100
        os.utime(stale, (aged, aged))
        os.utime(fresh, (now, now))

        dsl._sweep_stale_throttles(now)

        assert not stale.exists()
        assert fresh.exists()

    @pytest.mark.unit
    def test_sweep_tolerates_missing_tempdir(self, tmp_path, monkeypatch):
        """
        Scenario: housekeeping over a temp dir that is not there
        GIVEN a temp dir path that does not exist
        WHEN sweeping stale throttles
        THEN nothing is raised and the directory is not created

        Creating it would be the tempting fix and the wrong one: the
        sweep is best-effort housekeeping and must leave no trace on a
        machine whose temp dir it cannot see.
        """
        absent = tmp_path / "does-not-exist"
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(absent))

        assert dsl._sweep_stale_throttles(1000.0) is None

        assert not absent.exists()

    @pytest.mark.unit
    def test_sweep_leaves_a_throttle_that_is_still_within_its_ttl(
        self, tmp_path, monkeypatch
    ):
        """
        Scenario: a live session's throttle file survives the sweep
        GIVEN a throttle file whose mtime is inside the TTL
        WHEN sweeping
        THEN the file is still there

        The counterpart to the stale case: a sweep that unlinked every
        throttle it found would reset the continuation count of every
        concurrent session on the machine.
        """
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        now = 1_000_000.0
        fresh = tmp_path / f"{dsl._THROTTLE_PREFIX}live.json"
        fresh.write_text("{}", encoding="utf-8")
        os.utime(fresh, (now - 1, now - 1))

        dsl._sweep_stale_throttles(now)

        assert fresh.exists()

    @pytest.mark.unit
    def test_sweep_only_targets_throttle_files(self, tmp_path, monkeypatch):
        """Given an unrelated old file, when sweeping, then it is left untouched."""
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        now = 1_000_000.0
        unrelated = tmp_path / "important-other-tool.json"
        unrelated.write_text("{}", encoding="utf-8")
        aged = now - dsl.THROTTLE_TTL_SECONDS - 100
        os.utime(unrelated, (aged, aged))

        dsl._sweep_stale_throttles(now)

        assert unrelated.exists()


class TestConfigurableContinuationLimit:
    """Feature: the continuation cap is configurable via env, default 10.

    As an operator running long autonomous sessions
    I want to raise or lower the auto-continue budget without editing code
    So that the cap fits the workload, while the safe default stays 10.
    """

    @pytest.mark.unit
    def test_default_when_env_unset(self, monkeypatch):
        """Given no override, when resolved, then the default constant (10)."""
        monkeypatch.delenv(dsl.MAX_CONTINUATIONS_ENV, raising=False)
        assert dsl._max_continuations() == dsl.MAX_CONTINUATIONS == 10

    @pytest.mark.unit
    def test_env_overrides_default(self, monkeypatch):
        """Given a valid override, when resolved, then the override wins."""
        monkeypatch.setenv(dsl.MAX_CONTINUATIONS_ENV, "5")
        assert dsl._max_continuations() == 5

    @pytest.mark.unit
    @pytest.mark.parametrize("bad", ["", "   ", "abc", "0", "-3", "3.5", "1e2"])
    def test_invalid_env_falls_back_to_default(self, monkeypatch, bad):
        """
        Scenario: a malformed or out-of-range override is ignored
        Given a non-positive-integer override
        When resolved
        Then the default is used (a bad env var must never disable the cap)
        """
        monkeypatch.setenv(dsl.MAX_CONTINUATIONS_ENV, bad)
        assert dsl._max_continuations() == dsl.MAX_CONTINUATIONS

    @pytest.mark.unit
    def test_env_limit_enforced_in_decide(self, tmp_path, monkeypatch):
        """
        Scenario: a lowered cap trips sooner
        Given a custom limit of 2 and the throttle already at 2 in-window
        When deciding on a continue turn with stop_hook_active
        Then the cap fires and the prompt names the configured limit (2)
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setenv(dsl.MAX_CONTINUATIONS_ENV, "2")
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Now I'll keep going forever."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("env1")
        dsl._write_throttle(throttle, 2, 1000.0)

        out = dsl.decide(
            {
                "session_id": "env1",
                "transcript_path": str(transcript),
                "stop_hook_active": True,
            },
            now=1001.0,
        )
        assert out.get("decision") is None
        assert "2" in out["reason"]

    @pytest.mark.unit
    def test_env_limit_allows_more_when_raised(self, tmp_path, monkeypatch):
        """
        Scenario: a raised cap permits longer runs
        Given a custom limit of 20 and the throttle at 10 (the old default)
        When deciding on a continue turn with stop_hook_active
        Then the turn still blocks, because 10 is below the configured 20
        """
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setenv(dsl.MAX_CONTINUATIONS_ENV, "20")
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(
            _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
        )
        throttle = dsl._throttle_path("env2")
        dsl._write_throttle(throttle, 10, 1000.0)

        out = dsl.decide(
            {
                "session_id": "env2",
                "transcript_path": str(transcript),
                "stop_hook_active": True,
            },
            now=1001.0,
        )
        assert out["decision"] == "block"


class TestLlmSecondShot:
    """Feature: the optional ``claude`` CLI second opinion fails closed.

    The CLI's stdout is untrusted subprocess output. Every failure, from a
    missing binary to malformed JSON, must return None so the deterministic
    STOP verdict stands.
    """

    @pytest.fixture
    def enabled(self, monkeypatch):
        monkeypatch.setenv("DOUBLE_SHOT_LATTE_LLM", "1")
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setattr(dsl.shutil, "which", lambda name: "/usr/bin/claude")

    def _reply(self, monkeypatch, stdout="", returncode=0, seen=None):
        def fake_run(cmd, **kwargs):
            if seen is not None:
                seen["cmd"] = cmd
                seen.update(kwargs)
            return dsl.subprocess.CompletedProcess(cmd, returncode, stdout, "")

        monkeypatch.setattr(dsl.subprocess, "run", fake_run)

    def _no_subprocess(self, monkeypatch):
        def refuse(*args, **kwargs):
            raise AssertionError("claude CLI must not run")

        monkeypatch.setattr(dsl.subprocess, "run", refuse)

    @pytest.mark.unit
    def test_disabled_by_default(self, monkeypatch):
        monkeypatch.delenv("DOUBLE_SHOT_LATTE_LLM", raising=False)
        monkeypatch.setattr(dsl.shutil, "which", lambda name: "/usr/bin/claude")
        self._no_subprocess(monkeypatch)
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    def test_judge_mode_never_recurses_into_the_cli(self, enabled, monkeypatch):
        monkeypatch.setenv(dsl.JUDGE_MODE_ENV, "true")
        self._no_subprocess(monkeypatch)
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    def test_missing_claude_binary_returns_none(self, enabled, monkeypatch):
        monkeypatch.setattr(dsl.shutil, "which", lambda name: None)
        self._no_subprocess(monkeypatch)
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "error",
        [OSError("exec failed"), dsl.subprocess.TimeoutExpired(["claude"], 8)],
    )
    def test_launch_failure_or_timeout_returns_none(self, enabled, monkeypatch, error):
        def raise_error(*args, **kwargs):
            raise error

        monkeypatch.setattr(dsl.subprocess, "run", raise_error)
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    def test_nonzero_exit_returns_none(self, enabled, monkeypatch):
        self._reply(
            monkeypatch,
            stdout='{"should_continue": true, "reasoning": "x"}',
            returncode=1,
        )
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "stdout",
        ["not json", '{"reasoning": "no verdict"}', '{"result": "{broken"}', "[]"],
    )
    def test_malformed_output_returns_none(self, enabled, monkeypatch, stdout):
        self._reply(monkeypatch, stdout=stdout)
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    def test_verdict_wrapped_in_a_result_string_is_unwrapped(
        self, enabled, monkeypatch
    ):
        inner = json.dumps({"should_continue": True, "reasoning": "next step named"})
        self._reply(monkeypatch, stdout=json.dumps({"result": inner}))
        assert dsl._llm_second_shot("text") == (
            True,
            "LLM second shot: next step named",
        )

    @pytest.mark.unit
    def test_cli_runs_in_judge_mode_with_the_tail_and_the_timeout(
        self, enabled, monkeypatch
    ):
        """
        Scenario: the CLI is consulted
        Given the feature is enabled
        When the second shot runs
        Then the child carries judge mode (so its own Stop hook does not
        recurse), receives only the message tail, and is bounded by
        LLM_TIMEOUT_SECONDS
        """
        seen = {}
        self._reply(
            monkeypatch,
            stdout='{"should_continue": false, "reasoning": "done"}',
            seen=seen,
        )
        text = "x" * (dsl.TAIL_CHARS + 50) + "END"
        assert dsl._llm_second_shot(text) == (False, "LLM second shot: done")
        assert seen["env"][dsl.JUDGE_MODE_ENV] == "true"
        assert seen["timeout"] == dsl.LLM_TIMEOUT_SECONDS
        assert seen["input"].endswith(text[-dsl.TAIL_CHARS :])
        assert "x" * (dsl.TAIL_CHARS + 1) not in seen["input"]


class TestMainEntryPoint:
    """Feature: the hook never crashes a stop, whatever stdin holds."""

    def _run_main(self, monkeypatch, capsys, stdin_text):
        monkeypatch.setattr(dsl.sys, "stdin", io.StringIO(stdin_text))
        with pytest.raises(SystemExit) as exc:
            dsl.main()
        return exc.value.code, json.loads(capsys.readouterr().out)

    @pytest.mark.unit
    @pytest.mark.parametrize("stdin_text", ["", "{not json", "[1, 2]"])
    def test_unreadable_event_approves_the_stop(
        self, monkeypatch, capsys, tmp_path, stdin_text
    ):
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        code, decision = self._run_main(monkeypatch, capsys, stdin_text)
        assert code == 0
        assert decision == {
            "reason": "Double Shot Latte: No transcript available; allowing stop.",
        }

    @pytest.mark.unit
    def test_internal_error_approves_the_stop_and_names_the_error(
        self, monkeypatch, capsys
    ):
        def explode(event, now):
            raise RuntimeError("disk on fire")

        monkeypatch.setattr(dsl, "decide", explode)
        code, decision = self._run_main(monkeypatch, capsys, "{}")
        assert code == 0
        assert decision.get("decision") is None
        assert "disk on fire" in decision["reason"]


class TestReadTail:
    """Feature: only the end of a large transcript is read."""

    @pytest.mark.unit
    def test_large_transcript_is_read_from_its_last_bytes(self, tmp_path, monkeypatch):
        monkeypatch.setattr(dsl, "TRANSCRIPT_READ_BYTES", 10)
        path = tmp_path / "t.jsonl"
        path.write_text("HEAD" * 20 + "0123456789")
        assert dsl._read_tail(path) == "0123456789"

    @pytest.mark.unit
    def test_unreadable_transcript_reads_as_empty(self, tmp_path):
        assert dsl._read_tail(tmp_path / "absent.jsonl") == ""


class TestThrottleWindowReset:
    """Feature: an old continuation count does not carry into a new window."""

    @pytest.mark.unit
    def test_count_restarts_when_last_continuation_is_outside_the_window(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.delenv("DOUBLE_SHOT_LATTE_LLM", raising=False)
        transcript = tmp_path / "t.jsonl"
        transcript.write_text(_assistant_line("Next, I'll run the tests.") + "\n")
        throttle = dsl._throttle_path("s1")
        now = 10_000.0
        dsl._write_throttle(throttle, 7, now - 301)

        decision = dsl.decide(
            {"session_id": "s1", "transcript_path": str(transcript)}, now
        )

        assert decision["decision"] == "block"
        assert dsl._read_throttle(throttle) == (1, now)


@pytest.mark.unit
def test_cap_trips_when_turns_are_slower_than_the_window(tmp_path, monkeypatch):
    """Each continuation more than 300 s apart reset the count, so a slow
    autonomous loop never reached the cap (HER-1).
    """
    monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
    monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(
        _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
    )
    event = {"session_id": "slow", "transcript_path": str(transcript)}

    decisions = [
        dsl.decide({**event, "stop_hook_active": i > 0}, now=1000.0 + 400 * i)
        for i in range(dsl.MAX_CONTINUATIONS + 2)
    ]

    assert any(d.get("decision") is None for d in decisions)


@pytest.mark.unit
def test_a_fresh_turn_starts_a_new_count(tmp_path, monkeypatch):
    """A turn the user started is a new chain, whatever the old count."""
    monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
    monkeypatch.setattr(dsl.tempfile, "gettempdir", lambda: str(tmp_path))
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(
        _assistant_line("Tests pass. Now I'll update the docs."), encoding="utf-8"
    )
    dsl._write_throttle(dsl._throttle_path("fresh"), dsl.MAX_CONTINUATIONS, 1000.0)

    out = dsl.decide(
        {
            "session_id": "fresh",
            "transcript_path": str(transcript),
            "stop_hook_active": False,
        },
        now=1001.0,
    )
    assert out["decision"] == "block"


class TestCustomJudgeCommand:
    """Feature: the second opinion can come from any command-line model.

    ``DOUBLE_SHOT_LATTE_JUDGE_CMD`` replaces the ``claude`` CLI. The command
    reads the prompt on stdin and its reply ends with a JSON verdict. One
    that cannot be read keeps the deterministic verdict.
    """

    @pytest.fixture
    def enabled(self, monkeypatch):
        monkeypatch.setenv("DOUBLE_SHOT_LATTE_LLM", "1")
        monkeypatch.delenv(dsl.JUDGE_MODE_ENV, raising=False)
        monkeypatch.setenv(dsl.JUDGE_CMD_ENV, "llm -m small-model")
        monkeypatch.setattr(dsl.shutil, "which", lambda name: f"/usr/bin/{name}")

    def _reply(self, monkeypatch, stdout, seen):
        def fake_run(cmd, **kwargs):
            seen["cmd"] = cmd
            seen.update(kwargs)
            return dsl.subprocess.CompletedProcess(cmd, 0, stdout, "")

        monkeypatch.setattr(dsl.subprocess, "run", fake_run)

    @pytest.mark.unit
    def test_runs_the_named_command_with_a_json_instruction(self, enabled, monkeypatch):
        seen: dict = {}
        self._reply(
            monkeypatch, '{"should_continue": true, "reasoning": "says next"}', seen
        )
        assert dsl._llm_second_shot("Next, I'll run the tests.") == (
            True,
            "LLM second shot: says next",
        )
        assert seen["cmd"] == ["/usr/bin/llm", "-m", "small-model"]
        assert "Reply with only a JSON object" in seen["input"]
        assert seen["env"][dsl.JUDGE_MODE_ENV] == "true"

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "stdout",
        [
            'Sure!\n{"should_continue": true, "reasoning": "says next"}\n',
            '```json\n{\n"should_continue": true,\n"reasoning": "says next"\n}\n```',
        ],
        ids=["last-line", "final-fence"],
    )
    def test_a_verdict_that_ends_the_reply_is_read(self, enabled, monkeypatch, stdout):
        self._reply(monkeypatch, stdout, {})
        assert dsl._llm_second_shot("text") == (True, "LLM second shot: says next")

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "stdout",
        [
            'The message says {"should_continue": true} but that is quoted; '
            "the answer is no.",
            'It says:\n{"should_continue": true}\nThat is quoted. No.',
            'It says:\n```\n{"should_continue": true}\n```\nThat is quoted. No.',
            'No, it only says {"should_continue": true}',
        ],
        ids=["inline", "own-line", "fenced", "line-end"],
    )
    def test_a_quoted_verdict_is_not_the_answer(self, enabled, monkeypatch, stdout):
        """The prompt holds the message being judged, and a judge may quote it."""
        self._reply(monkeypatch, stdout, {})
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    @pytest.mark.parametrize("value", ['"false"', '"true"', "1", "null", "[0]"])
    def test_a_verdict_that_is_not_a_boolean_falls_back(
        self, enabled, monkeypatch, value
    ):
        """Only the claude CLI enforces the schema, and "false" is truthy."""
        self._reply(monkeypatch, f'{{"should_continue": {value}}}', {})
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "stdout",
        ["no json here", "{broken", '{"reasoning": "no verdict"}', "[1, 2]"],
    )
    def test_unreadable_output_falls_back(self, enabled, monkeypatch, stdout):
        self._reply(monkeypatch, stdout, {})
        assert dsl._llm_second_shot("text") is None

    @pytest.mark.unit
    @pytest.mark.parametrize("raw", ["ollama-typo run x", 'llm "unclosed', "''"])
    def test_an_unusable_command_asks_no_model_and_names_the_variable(
        self, enabled, monkeypatch, capsys, raw
    ):
        """Claude is installed, and the operator chose another judge.

        Falling back to it would send the message where they said not to.
        """
        monkeypatch.setenv(dsl.JUDGE_CMD_ENV, raw)
        monkeypatch.setattr(
            dsl.shutil,
            "which",
            lambda name: "/usr/bin/claude" if name == "claude" else None,
        )
        seen: dict = {}
        self._reply(monkeypatch, '{"should_continue": true}', seen)
        assert dsl._llm_second_shot("text") is None
        assert seen == {}
        assert dsl.JUDGE_CMD_ENV in capsys.readouterr().err

    @pytest.mark.unit
    def test_a_blank_command_is_unset(self, enabled, monkeypatch):
        monkeypatch.setenv(dsl.JUDGE_CMD_ENV, "   ")
        seen: dict = {}
        self._reply(monkeypatch, '{"should_continue": false}', seen)
        assert dsl._llm_second_shot("text") is not None
        assert seen["cmd"][0] == "/usr/bin/claude"

    @pytest.mark.unit
    def test_a_claude_result_wrapper_that_is_not_json_falls_back(self):
        assert dsl._parse_verdict('{"result": "not json"}') is None

    @pytest.mark.unit
    def test_braces_in_prose_that_are_not_json_fall_back(self):
        assert dsl._parse_verdict("I would say {continue}.") is None


@pytest.mark.unit
def test_exported_settings_do_not_reach_the_tests():
    """A developer who exports the README's variables still gets a green suite."""
    probe = "tests/unit/test_double_shot_latte.py::TestLlmSecondShot"
    result = dsl.subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--override-ini=addopts=", probe],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, dsl.JUDGE_CMD_ENV: "false", dsl.JUDGE_MODE_ENV: "true"},
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stdout
