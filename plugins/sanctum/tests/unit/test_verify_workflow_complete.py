"""Tests for verify_workflow_complete: a note when edits go untested."""

from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from hooks.verify_workflow_complete import _untested_edits, main


def _user_prompt(text: str) -> dict:
    return {"type": "user", "message": {"role": "user", "content": text}}


def _tool_use(name: str, **tool_input: str) -> dict:
    return {
        "type": "assistant",
        "message": {
            "role": "assistant",
            "content": [{"type": "tool_use", "name": name, "input": tool_input}],
        },
    }


def _edit(path: str = "src/app.py", tool: str = "Edit") -> dict:
    return _tool_use(tool, file_path=path)


def _bash(command: str) -> dict:
    return _tool_use("Bash", command=command)


def _tool_result() -> dict:
    return {
        "type": "user",
        "message": {
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "t1"}],
        },
    }


def _run(monkeypatch, capsys, payload: object) -> str:
    """Run the hook on ``payload`` and return what it printed."""
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    monkeypatch.setattr("sys.stdin", io.StringIO(raw))
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 0
    return capsys.readouterr().out


def _transcript(tmp_path: Path, rows: list[dict]) -> str:
    path = tmp_path / "session.jsonl"
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return str(path)


def _say(tmp_path, monkeypatch, capsys, rows: list[dict]) -> str:
    return _run(monkeypatch, capsys, {"transcript_path": _transcript(tmp_path, rows)})


@pytest.mark.unit
@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit", "NotebookEdit"])
def test_untested_code_edit_is_named(tool, tmp_path, monkeypatch, capsys) -> None:
    """
    GIVEN a turn that edited a code file and ran no test
    WHEN the turn ends
    THEN a one-line systemMessage names the file, and nothing blocks
    """
    rows = [_user_prompt("implement it"), _edit("src/app.py", tool), _tool_result()]
    output = json.loads(_say(tmp_path, monkeypatch, capsys, rows))

    assert output == {
        "systemMessage": "[sanctum] This turn edited 1 file (app.py) "
        "and ran no tests after the last edit."
    }


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    [
        "uv run python -m pytest tests -q",
        "cd plugins/x && make test",
        "make -C plugins/sanctum test-unit",
        "npm run test",
        "cargo test --all",
        "go test ./...",
    ],
)
def test_a_test_run_after_the_edit_keeps_it_quiet(
    command, tmp_path, monkeypatch, capsys
) -> None:
    """
    GIVEN a turn that edited code and then ran a test command
    WHEN the turn ends
    THEN the hook says nothing
    """
    rows = [
        _user_prompt("fix it"),
        _edit(),
        _tool_result(),
        _bash(command),
        _tool_result(),
    ]
    assert _say(tmp_path, monkeypatch, capsys, rows) == ""


@pytest.mark.unit
def test_an_edit_after_the_last_test_run_is_named(
    tmp_path, monkeypatch, capsys
) -> None:
    """
    GIVEN tests ran, then another file was edited
    WHEN the turn ends
    THEN only the file edited after the test run is named
    """
    rows = [
        _user_prompt("fix it"),
        _edit("src/a.py"),
        _bash("pytest -q"),
        _edit("src/b.py"),
        _edit("src/b.py"),
    ]
    message = json.loads(_say(tmp_path, monkeypatch, capsys, rows))["systemMessage"]

    assert "1 file (b.py)" in message
    assert "a.py" not in message


@pytest.mark.unit
def test_many_files_are_counted_not_all_listed(tmp_path, monkeypatch, capsys) -> None:
    rows = [_user_prompt("go"), *(_edit(f"src/m{i}.py") for i in range(5))]
    message = json.loads(_say(tmp_path, monkeypatch, capsys, rows))["systemMessage"]

    assert "5 files (m0.py, m1.py, m2.py and 2 more)" in message


@pytest.mark.unit
def test_documentation_edits_need_no_test_run(tmp_path, monkeypatch, capsys) -> None:
    rows = [_user_prompt("update docs"), _edit("README.md"), _edit("docs/a.rst")]
    assert _say(tmp_path, monkeypatch, capsys, rows) == ""


@pytest.mark.unit
def test_a_bash_command_that_is_not_a_test_does_not_count(
    tmp_path, monkeypatch, capsys
) -> None:
    rows = [_user_prompt("go"), _edit(), _bash("ls tests/ && cat setup.cfg")]
    message = json.loads(_say(tmp_path, monkeypatch, capsys, rows))["systemMessage"]

    assert "app.py" in message


@pytest.mark.unit
def test_a_meta_user_row_after_an_edit_does_not_end_the_turn(
    tmp_path, monkeypatch, capsys
) -> None:
    """A harness-injected user row (isMeta) is not the user starting a turn."""
    meta = {**_user_prompt("<system-reminder>...</system-reminder>"), "isMeta": True}
    rows = [_user_prompt("implement it"), _edit(), _tool_result(), meta]

    assert "app.py" in _say(tmp_path, monkeypatch, capsys, rows)


@pytest.mark.unit
def test_no_message_when_the_turn_only_read(tmp_path, monkeypatch, capsys) -> None:
    rows = [_user_prompt("what does x do?"), _tool_use("Read"), _tool_result()]
    assert _say(tmp_path, monkeypatch, capsys, rows) == ""


@pytest.mark.unit
def test_edit_in_an_earlier_turn_is_not_repeated(tmp_path, monkeypatch, capsys) -> None:
    rows = [
        _user_prompt("implement it"),
        _edit(),
        _tool_result(),
        _user_prompt("thanks, now explain it"),
        _tool_use("Read"),
        _tool_result(),
    ]
    assert _say(tmp_path, monkeypatch, capsys, rows) == ""


@pytest.mark.unit
def test_no_message_while_a_stop_hook_is_already_continuing(
    tmp_path, monkeypatch, capsys
) -> None:
    rows = [_user_prompt("implement it"), _edit()]
    payload = {"transcript_path": _transcript(tmp_path, rows), "stop_hook_active": True}

    assert _run(monkeypatch, capsys, payload) == ""


@pytest.mark.unit
@pytest.mark.parametrize(
    "payload",
    ["", "not json", [], {}, {"transcript_path": "/nonexistent/x.jsonl"}],
)
def test_no_message_without_a_readable_transcript(payload, monkeypatch, capsys) -> None:
    assert _run(monkeypatch, capsys, payload) == ""


@pytest.mark.unit
def test_edit_in_a_large_transcript_tail_is_found(
    tmp_path, monkeypatch, capsys
) -> None:
    padding = [_tool_use("Read"), _tool_result()] * 4000
    rows = [_user_prompt("old"), *padding, _user_prompt("go"), _edit(tool="Write")]

    assert "app.py" in _say(tmp_path, monkeypatch, capsys, rows)


@pytest.mark.unit
def test_a_turn_longer_than_the_tail_stays_quiet(tmp_path, monkeypatch, capsys) -> None:
    """
    GIVEN a turn whose prompt row lies before the part of the file read
    WHEN its last rows hold an edit and no test run
    THEN the hook says nothing, since the cut-off part may hold a test run
    """
    padding = [_tool_use("Read"), _tool_result()] * 8000
    rows = [_user_prompt("go"), *padding, _edit()]

    assert _say(tmp_path, monkeypatch, capsys, rows) == ""


def _write_rows(path: Path, lines: list[str]) -> str:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def test_edit_is_found_past_lines_that_are_not_objects(tmp_path: Path) -> None:
    """
    GIVEN a turn whose last lines are cut JSON and a JSON array
    WHEN the turn is read
    THEN the edit before them is still found
    """
    rows = [json.dumps(_user_prompt("go")), json.dumps(_edit()), "not json {", "[1, 2]"]

    assert _untested_edits(_write_rows(tmp_path / "t.jsonl", rows)) == ["src/app.py"]
