"""Tests for the self_improve transcript miner, aggregator and ledger.

Feature: turn a finished session into evidence the next one can use
    As a maintainer of an agent harness
    I want the previous session's friction mined from its transcript
    So that improvements rest on what happened, not on what was recalled
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from self_improve import (
    Improvement,
    aggregate,
    assess_ledger,
    command_head,
    earlier_sessions,
    fingerprint,
    main,
    mine,
    project_dir_for,
    record_ledger,
)

SESSION = "11111111-2222-3333-4444-555555555555"


def _assistant_tool(tool_id: str, name: str, tool_input: dict) -> dict:
    return {
        "type": "assistant",
        "sessionId": SESSION,
        "timestamp": "2026-12-15T10:00:00Z",
        "gitBranch": "feature-x",
        "cwd": "/repo",
        "message": {
            "role": "assistant",
            "content": [
                {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
            ],
            "usage": {
                "input_tokens": 10,
                "output_tokens": 5,
                "cache_read_input_tokens": 100,
                "cache_creation_input_tokens": 50,
            },
        },
    }


def _result(
    tool_id: str, text: str, *, is_error: bool = False, extra: dict | None = None
) -> dict:
    record = {
        "type": "user",
        "sessionId": SESSION,
        "timestamp": "2026-12-15T10:05:00Z",
        "message": {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": tool_id,
                    "content": text,
                    "is_error": is_error,
                }
            ],
        },
    }
    record.update(extra or {})
    return record


def _prompt(text: str) -> dict:
    return {
        "type": "user",
        "sessionId": SESSION,
        "timestamp": "2026-12-15T09:59:00Z",
        "message": {"role": "user", "content": text},
    }


def _write(path: Path, records: list, *, raw_lines: tuple[str, ...] = ()) -> Path:
    lines = [json.dumps(r) for r in records] + list(raw_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def transcript(tmp_path: Path) -> Path:
    records = [
        _prompt("Fix the flaky test in the analyzer"),
        _assistant_tool("w1", "Write", {"file_path": "/repo/a.py", "content": "x"}),
        _result(
            "w1",
            "PreToolUse:Write hook error: BLOCKED: inline lint suppression "
            "comments are not allowed.",
            is_error=True,
            extra={
                "permissionDecision": {
                    "decision": "reject",
                    "source": "hook",
                    "reasonCode": "hook:PreToolUse",
                }
            },
        ),
    ]
    for i in range(3):
        records.append(
            _assistant_tool(f"b{i}", "Bash", {"command": "cd /repo && make test-all"})
        )
        records.append(
            _result(f"b{i}", f"Exit code 2\nmake: *** [test] Error {i}", is_error=True)
        )
    for i in range(4):
        records.append(_assistant_tool(f"r{i}", "Read", {"file_path": "/repo/b.py"}))
        records.append(_result(f"r{i}", "contents"))
    records.append(
        _assistant_tool("c1", "Bash", {"command": "git commit -m 'fix: analyzer'"})
    )
    records.append(_result("c1", "[feature-x 1a2b3c4] fix: analyzer\n 1 file changed"))
    records.append(_assistant_tool("t1", "Bash", {"command": "uv run pytest -q"}))
    records.append(_result("t1", "===== 41 passed, 2 failed in 3.1s ====="))
    records.append(
        _assistant_tool("s1", "Skill", {"skill": "superpowers:test-driven-development"})
    )
    records.append(_result("s1", "Launching skill"))
    records.append(
        {"type": "system", "subtype": "compact_boundary", "sessionId": SESSION}
    )
    return _write(tmp_path / f"{SESSION}.jsonl", records, raw_lines=("{not json",))


class TestMine:
    """Scenario: one transcript becomes one digest of typed signals."""

    def test_metadata_and_counts(self, transcript: Path) -> None:
        digest = mine(transcript)

        assert digest["schema"] == "self-improve-digest/1"
        assert digest["session_id"] == SESSION
        assert digest["branch"] == "feature-x"
        assert digest["counts"]["malformed_lines"] == 1
        assert digest["counts"]["compactions"] == 1
        assert digest["tools"]["Bash"]["calls"] == 5
        assert digest["tools"]["Bash"]["errors"] == 3
        assert digest["prompts"] == ["Fix the flaky test in the analyzer"]
        assert digest["skills"] == ["superpowers:test-driven-development"]

    def test_hook_block_is_one_signal_not_also_a_tool_error(
        self, transcript: Path
    ) -> None:
        kinds = [s["kind"] for s in mine(transcript)["signals"]]

        assert kinds.count("hook_block") == 1
        assert "tool_error" not in kinds

    def test_repeated_failure_is_a_retry_loop(self, transcript: Path) -> None:
        signals = mine(transcript)["signals"]
        loops = [s for s in signals if s["kind"] == "retry_loop"]

        assert len(loops) == 1
        assert loops[0]["detail"]["count"] == 3
        assert loops[0]["fingerprint"] == "retry_loop:make test-all"

    def test_rereads_and_outcomes(self, transcript: Path) -> None:
        digest = mine(transcript)
        rereads = [s for s in digest["signals"] if s["kind"] == "reread"]

        assert [s["detail"]["path"] for s in rereads] == ["/repo/b.py"]
        assert digest["outcomes"]["commits"] == 1
        assert digest["outcomes"]["tests_passed"] == 41
        assert digest["outcomes"]["tests_failed"] == 2

    def test_every_signal_points_at_its_line(self, transcript: Path) -> None:
        lines = transcript.read_text().splitlines()
        for signal in mine(transcript)["signals"]:
            line = signal["evidence"]["line"]
            assert 1 <= line <= len(lines), signal

    def test_tokens_are_summed(self, transcript: Path) -> None:
        digest = mine(transcript)
        responses = digest["counts"]["assistant_records"]

        assert responses == 11
        assert digest["tokens"]["output"] == 5 * responses
        assert digest["tokens"]["cache_read"] == 100 * responses

    def test_a_repeated_message_id_is_counted_once(self, tmp_path: Path) -> None:
        split = _assistant_tool("x1", "Read", {"file_path": "/a"})
        split["message"]["id"] = "msg_1"
        digest = mine(_write(tmp_path / "s.jsonl", [split, split]))

        assert digest["tokens"]["output"] == 5

    def test_a_no_match_search_is_not_a_failure(self, tmp_path: Path) -> None:
        records = [
            _assistant_tool("g1", "Bash", {"command": "rg -n missing_symbol src"}),
            _result("g1", "Exit code 1", is_error=True),
        ]
        digest = mine(_write(tmp_path / "s.jsonl", records))

        assert digest["signals"] == []

    def test_a_chain_after_a_search_can_still_fail(self, tmp_path: Path) -> None:
        records = [
            _assistant_tool("g1", "Bash", {"command": "rg -l x src && make test"}),
            _result("g1", "Exit code 1", is_error=True),
        ]
        digest = mine(_write(tmp_path / "s.jsonl", records))

        assert [s["kind"] for s in digest["signals"]] == ["bash_failure"]


class TestDogfoodGaps:
    """Scenario: shapes found by running the miner on a real session."""

    def test_a_quiet_commit_still_counts(self, tmp_path: Path) -> None:
        records = [
            _assistant_tool("c1", "Bash", {"command": "git commit -q -F - <<'EOF'"}),
            _result("c1", ""),
            _assistant_tool("c2", "Bash", {"command": "git cherry-pick --continue"}),
            _result("c2", "Exit code 1\nerror: hook failed", is_error=True),
        ]
        digest = mine(_write(tmp_path / "s.jsonl", records))

        assert digest["outcomes"]["commits"] == 1

    def test_a_slash_command_is_the_users_prompt(self, tmp_path: Path) -> None:
        text = (
            "<command-message>attune:mission</command-message>\n"
            "<command-name>/attune:mission</command-name>\n"
            "<command-args>build the thing</command-args>"
        )
        digest = mine(_write(tmp_path / "s.jsonl", [_prompt(text)]))

        assert digest["prompts"] == ["/attune:mission build the thing"]

    def test_tool_output_volume_is_measured(self, tmp_path: Path) -> None:
        records = [
            _assistant_tool("r1", "Read", {"file_path": "/a"}),
            _result("r1", "x" * 1234),
        ]
        digest = mine(_write(tmp_path / "s.jsonl", records))

        assert digest["tools"]["Read"]["output_chars"] == 1234

    def test_test_runs_are_counted(self, transcript: Path) -> None:
        assert mine(transcript)["outcomes"]["test_runs"] == 1


class TestCommitCount:
    """Scenario: only a command that made a commit counts as shipped work."""

    @pytest.mark.parametrize(
        "command",
        [
            "git commit -m y",
            "git -C /x commit -m y",
            "git -C '/my dir' commit -m y",
            "git -c user.name=me -c commit.gpgsign=false commit -m y",
            "git --no-pager commit -m y",
            "GIT_EDITOR=true git commit --amend",
            "cd /r && git add -A && git commit -m y",
            "git add -A; git -C /x commit -m y",
            "make lint\ngit commit -m y 2>&1 | tail -3",
            "if git diff --quiet; then git commit -m y; fi",
            "git commit -m 'document --abort and --dry-run'",
            "git merge --abort; git commit -m y",
            "git merge feature",
            "git revert abc1234",
            "git cherry-pick --continue",
        ],
    )
    def test_a_committing_command_counts(self, tmp_path: Path, command: str) -> None:
        assert self._commits(tmp_path, command) == 1

    @pytest.mark.parametrize(
        "command",
        [
            "git merge-base master HEAD",
            "git -C /x merge-base master HEAD",
            "git merge --abort",
            "git merge --quit",
            "git revert --abort",
            "git log --grep='git commit'",
            'git log --grep="x; git commit"',
            "echo git commit",
            "git log commit",
            "git commit-tree abc",
            "git commit --dry-run",
            "cat <<'EOF'\ngit commit -m y\nEOF",
        ],
    )
    def test_a_command_that_commits_nothing_does_not(
        self, tmp_path: Path, command: str
    ) -> None:
        assert self._commits(tmp_path, command) == 0

    @staticmethod
    def _commits(tmp_path: Path, command: str) -> int:
        records = [
            _assistant_tool("c1", "Bash", {"command": command}),
            _result("c1", ""),
        ]
        return mine(_write(tmp_path / "s.jsonl", records))["outcomes"]["commits"]


class TestSignalKinds:
    """Scenario: each transcript shape raises its own kind, at its own line."""

    REJECTED = {"permissionDecision": {"decision": "reject", "source": "user"}}
    STOP_HOOK = {
        "type": "system",
        "subtype": "stop_hook_summary",
        "sessionId": SESSION,
        "hookErrors": ["gate failed"],
    }

    @pytest.mark.parametrize(
        ("record", "kind"),
        [
            (_prompt("[Request interrupted by user]"), "interrupted"),
            (
                _result(
                    "e1", "partial", extra={"toolUseResult": {"interrupted": True}}
                ),
                "interrupted",
            ),
            (_result("e1", "No.", is_error=True, extra=REJECTED), "denial"),
            (
                _result("e1", "String to replace not found in file.", is_error=True),
                "edit_miss",
            ),
            (_result("e1", "File is locked", is_error=True), "tool_error"),
            (STOP_HOOK, "stop_hook_error"),
        ],
        ids=[
            "interrupted-turn",
            "interrupted-tool",
            "denial",
            "edit-miss",
            "tool-error",
            "stop-hook-error",
        ],
    )
    def test_one_record_raises_one_signal(
        self, tmp_path: Path, record: dict, kind: str
    ) -> None:
        records = [_assistant_tool("e1", "Edit", {"file_path": "/a"}), record]
        signals = mine(_write(tmp_path / "s.jsonl", records))["signals"]

        assert [(s["kind"], s["evidence"]["line"]) for s in signals] == [(kind, 2)]

    @pytest.mark.parametrize("flag", ["isMeta", "isCompactSummary"])
    def test_harness_rows_are_not_prompts(self, tmp_path: Path, flag: str) -> None:
        records = [{**_prompt("injected text"), flag: True}, _prompt("real ask")]
        digest = mine(_write(tmp_path / "s.jsonl", records))

        assert digest["prompts"] == ["real ask"]


class TestCommandHead:
    """Scenario: a failure is filed under the command that set the status."""

    def test_a_sequence_is_named_by_its_last_statement(self) -> None:
        # From session 9c69433b: rg succeeded, the trailing ls set exit 2.
        command = (
            'cd /repo && rg -n "^X" */Makefile | head -3; ls a/missing 2>/dev/null'
        )

        assert command_head(command) == "ls a/missing"

    def test_an_and_chain_names_every_link(self) -> None:
        # Either link can stop the chain, so neither alone is the culprit.
        assert (
            command_head("cd /r && make lint && make test") == "make lint && make test"
        )

    def test_a_pipeline_is_named_by_its_producer(self) -> None:
        assert command_head("uv run pytest tests -q | tail -5") == "uv run pytest"

    def test_a_heredoc_body_is_not_a_statement(self) -> None:
        command = "python3 - <<'EOF'\nimport json; print(1)\nEOF"

        assert command_head(command) == "python3"

    def test_a_trailing_cd_does_not_hide_the_command(self) -> None:
        assert command_head("pytest x; cd /tmp") == "pytest x"


class TestFingerprint:
    """Scenario: recurring signals match across sessions."""

    def test_paths_numbers_and_hex_are_normalized(self) -> None:
        a = fingerprint("bash_failure", "pytest /home/a/x.py failed 3 at 0xdeadbeef")
        b = fingerprint("bash_failure", "pytest /tmp/y/z.py failed 41 at 0x1234")

        assert a == b

    def test_kind_is_part_of_the_print(self) -> None:
        assert fingerprint("hook_block", "x") != fingerprint("tool_error", "x")

    def test_a_cut_at_a_space_leaves_no_trailing_space(self) -> None:
        once = fingerprint("tool_error", "x" * 79 + " tail")
        kind, _, text = once.partition(":")

        assert once == "tool_error:" + "x" * 79
        assert fingerprint(kind, text) == once


class TestEarlierSessions:
    """Scenario: the running session is never the one mined."""

    def test_other_sessions_come_newest_first(self, tmp_path: Path) -> None:
        old = tmp_path / "old.jsonl"
        new = tmp_path / "new.jsonl"
        current = tmp_path / "current.jsonl"
        for i, path in enumerate((old, new, current)):
            path.write_text("{}\n")
            os.utime(path, (1000 + i, 1000 + i))

        assert earlier_sessions(tmp_path, exclude="current") == [new, old]

    def test_without_exclude_the_newest_is_taken_as_running(
        self, tmp_path: Path
    ) -> None:
        for i, name in enumerate(("old", "running")):
            path = tmp_path / f"{name}.jsonl"
            path.write_text("{}\n")
            os.utime(path, (1000 + i, 1000 + i))

        assert earlier_sessions(tmp_path) == [tmp_path / "old.jsonl"]

    def test_mine_reports_when_only_the_excluded_session_exists(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        (tmp_path / "current.jsonl").write_text("{}\n")
        argv = ["mine", "--project-dir", str(tmp_path), "--exclude-session", "current"]

        assert main(argv) == 2
        assert "no earlier transcript" in capsys.readouterr().err

    def test_project_dir_matches_the_harness_slug(self, tmp_path: Path) -> None:
        got = project_dir_for(Path("/home/me/my.repo"), home=tmp_path)

        assert got == tmp_path / ".claude" / "projects" / "-home-me-my-repo"


def _digest(session: str, fingerprints: list[str], days_ago: int) -> dict:
    when = datetime(2026, 12, 15, tzinfo=timezone.utc) - timedelta(days=days_ago)
    return {
        "session_id": session,
        "started": when.isoformat(),
        "signals": [
            {"kind": fp.split(":")[0], "fingerprint": fp, "weight": 3}
            for fp in fingerprints
        ],
    }


class TestAggregate:
    """Scenario: graduation uses the friction-detector formula."""

    def test_recent_recurring_signal_reaches_tier_three(self) -> None:
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        digests = [
            _digest("s1", ["hook_block:x", "hook_block:x"], 1),
            _digest("s2", ["hook_block:x", "hook_block:x"], 2),
            _digest("s3", ["hook_block:x", "hook_block:x", "reread:y"], 3),
        ]
        rows = {r["fingerprint"]: r for r in aggregate(digests, now=now)}

        assert rows["hook_block:x"]["sessions"] == 3
        assert rows["hook_block:x"]["score"] == pytest.approx(18.0)
        assert rows["hook_block:x"]["tier"] == 3
        assert rows["reread:y"]["tier"] == 1

    def test_old_signals_decay(self) -> None:
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        rows = aggregate([_digest("s1", ["tool_error:z"] * 10, 40)], now=now)

        assert rows[0]["score"] == pytest.approx(3.0)


class TestLedger:
    """Scenario: each run judges the changes earlier runs made."""

    def test_record_then_assess(self, tmp_path: Path) -> None:
        ledger = tmp_path / "ledger.json"
        record_ledger(
            ledger,
            Improvement(
                "hook_block:x",
                "add ruff per-file-ignore guidance to skill",
                "no inline-suppression blocks next session",
                "abc1234",
            ),
            when="2026-12-10T00:00:00+00:00",
        )
        record_ledger(
            ledger,
            Improvement("reread:y", "index the module", "fewer rereads", "def5678"),
            when="2026-12-10T00:00:00+00:00",
        )
        later = [
            _digest("s4", ["reread:y"], 2),
            _digest("s5", [], 1),
        ]
        verdicts = {
            v["fingerprint"]: v["verdict"] for v in assess_ledger(ledger, later)
        }

        assert verdicts == {"hook_block:x": "effective", "reread:y": "recurred"}

    def test_a_fingerprint_the_miner_cannot_emit_is_manual(
        self, tmp_path: Path
    ) -> None:
        """Absence of a signal nothing produces is not evidence the change worked."""
        ledger = tmp_path / "ledger.json"
        record_ledger(
            ledger,
            Improvement("metric:bash share", "hint at Read", "share falls", "abc"),
            when="2026-12-10T00:00:00+00:00",
        )
        later = [_digest(f"s{i}", [], 1) for i in range(5)]

        (verdict,) = assess_ledger(ledger, later)

        assert verdict["verdict"] == "manual"

    @pytest.mark.parametrize(
        ("head", "failures"),
        [
            ("uv run pytest", 2),
            ("uv run pytest", 3),
            # Heads whose print is cut inside or just before " exit <n>".
            ("make " + "x" * 70, 3),
            ("make " + "x" * 74, 3),
            ("make " + "x" * 90, 3),
        ],
    )
    def test_a_failure_that_became_a_retry_loop_recurred(
        self, tmp_path: Path, head: str, failures: int
    ) -> None:
        """Three failures raise only retry_loop, which is the same head worse."""
        ledger = tmp_path / "ledger.json"
        target = fingerprint("bash_failure", f"{head} exit 1")
        record_ledger(
            ledger,
            Improvement(target, "c", "fewer failures", "abc"),
            when="2026-12-10T00:00:00+00:00",
        )
        records = []
        for i in range(failures):
            records.append(_assistant_tool(f"b{i}", "Bash", {"command": head}))
            records.append(_result(f"b{i}", "Exit code 1\nboom", is_error=True))
        worse = mine(_write(tmp_path / "s.jsonl", records))

        (verdict,) = assess_ledger(ledger, [worse, _digest("s2", [], 1)])

        assert verdict["verdict"] == "recurred"
        assert verdict["recurred_in"] == [SESSION]

    def test_a_retry_loop_on_another_head_is_not_a_recurrence(
        self, tmp_path: Path
    ) -> None:
        ledger = tmp_path / "ledger.json"
        record_ledger(
            ledger,
            Improvement("bash_failure:uv run pytest exit <n>", "c", "p", "r"),
            when="2026-12-10T00:00:00+00:00",
        )
        later = [_digest("s1", ["retry_loop:make test"], 2), _digest("s2", [], 1)]

        assert assess_ledger(ledger, later)[0]["verdict"] == "effective"

    def test_a_hand_typed_fingerprint_is_matched(self, tmp_path: Path) -> None:
        """`exit 1` names the same friction as the miner's `exit <n>`."""
        ledger = tmp_path / "ledger.json"
        record_ledger(
            ledger,
            Improvement("bash_failure:uv run pytest exit 1", "c", "p", "r"),
            when="2026-12-10T00:00:00+00:00",
        )
        later = [
            _digest("s1", ["bash_failure:uv run pytest exit <n>"], 2),
            _digest("s2", [], 1),
        ]

        assert assess_ledger(ledger, later)[0]["verdict"] == "recurred"

    def test_too_few_later_sessions_is_pending(self, tmp_path: Path) -> None:
        ledger = tmp_path / "ledger.json"
        record_ledger(
            ledger,
            Improvement("hook_block:x", "c", "p", "r"),
            when="2026-12-14T00:00:00+00:00",
        )
        verdicts = assess_ledger(ledger, [_digest("s1", [], 0)])

        assert verdicts[0]["verdict"] == "pending"

    def test_sessions_before_the_change_do_not_count(self, tmp_path: Path) -> None:
        ledger = tmp_path / "ledger.json"
        record_ledger(
            ledger,
            Improvement("hook_block:x", "c", "p", "r"),
            when="2026-12-14T12:00:00+00:00",
        )
        earlier = [_digest("s1", ["hook_block:x"], 3), _digest("s2", [], 5)]

        assert assess_ledger(ledger, earlier)[0]["verdict"] == "pending"

    def test_an_improvement_without_a_prediction_is_refused(self) -> None:
        with pytest.raises(ValueError, match="prediction"):
            Improvement("hook_block:x", "change", "  ", "abc1234")


class TestCli:
    """Scenario: the command line writes a digest a workflow can read."""

    def test_mine_writes_json(
        self, transcript: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        out = tmp_path / "digest.json"

        assert main(["mine", "--transcript", str(transcript), "--out", str(out)]) == 0
        assert json.loads(out.read_text())["session_id"] == SESSION

    def test_current_mines_the_running_session(
        self, transcript: Path, tmp_path: Path
    ) -> None:
        older = tmp_path / "older.jsonl"
        older.write_text(json.dumps(_prompt("old work")) + "\n")
        os.utime(older, (1000, 1000))
        out = tmp_path / "d.json"

        code = main(
            ["mine", "--current", "--project-dir", str(tmp_path), "--out", str(out)]
        )

        assert code == 0
        assert json.loads(out.read_text())["session_id"] == SESSION

    def test_current_with_no_transcripts_is_an_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = main(["mine", "--current", "--project-dir", str(tmp_path)])

        assert code == 2
        assert "no transcript" in capsys.readouterr().err

    def test_missing_transcript_is_an_error_not_a_trace(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        code = main(["mine", "--transcript", str(tmp_path / "nope.jsonl")])

        assert code == 2
        assert "nope.jsonl" in capsys.readouterr().err
