"""Handoff units staged by the CLI reach ``+recall`` through the Stop hook.

The session-handoff skill told the model to write
``data/state/handoff_units.json``, a path relative to wherever the
session was working. The Stop hook drains the file under the plugin's
persistent root, so a unit written from any project directory was never
read. Every session record checked on an install held no units, and
``+recall`` matched nothing.

``memory_palace_cli.py handoff stage`` writes to the path the hook
drains. These tests pin that the two paths agree, that a unit the hook
would drop is refused at staging, and that a staged unit comes back
from ``+recall``.
"""

from __future__ import annotations

import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

_PLUGIN_ROOT = Path(__file__).resolve().parents[2]
_HOOKS = _PLUGIN_ROOT / "hooks"


def _load(name: str, path: Path) -> ModuleType:
    """Import a script by path; hooks and the CLI are not installed modules."""
    for entry in (str(_PLUGIN_ROOT / "src"), str(_HOOKS)):
        if entry not in sys.path:
            sys.path.insert(0, entry)
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


recall = _load("_recall", _HOOKS / "_recall.py")
lc = _load("session_lifecycle", _HOOKS / "session_lifecycle.py")
cli_module = _load(
    "memory_palace_cli", _PLUGIN_ROOT / "scripts" / "memory_palace_cli.py"
)


@pytest.fixture
def cli(tmp_path, monkeypatch):
    """Root a CLI at tmp_path, with no operator data directory in reach."""
    monkeypatch.delenv("MEMORY_PALACE_DATA_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    instance = cli_module.MemoryPalaceCLI()
    instance.plugin_dir = tmp_path
    return instance


UNIT = {
    "thread": "bandit profiles",
    "type": "decision",
    "date": "2026-12-14",
    "state": "split production and tests profiles",
    "why": "asserts in tests are not a finding",
}


def test_the_cli_stages_where_the_stop_hook_drains(monkeypatch) -> None:
    """Rooted at the same plugin directory, both name one file."""
    monkeypatch.delenv("MEMORY_PALACE_DATA_DIR", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    instance = cli_module.MemoryPalaceCLI()
    instance.plugin_dir = _PLUGIN_ROOT

    assert instance.handoff_staging_path() == lc._STAGING_PATH


def test_a_unit_the_hook_would_drop_is_refused(cli) -> None:
    """An unknown type fails at staging, where someone sees it.

    At Stop it would be dropped with a log warning nobody reads.
    """
    cli.handoff_stage(json.dumps({"units": [dict(UNIT, type="note")]}))

    assert cli.had_error
    assert not cli.handoff_staging_path().exists()


def test_staging_twice_keeps_both_batches(cli) -> None:
    """A second batch before the next Stop adds to the first."""
    second = dict(UNIT, thread="recall staging", state="cli writes it")
    cli.handoff_stage(json.dumps({"units": [UNIT]}))
    cli.handoff_stage(json.dumps({"units": [second]}))

    staged = json.loads(cli.handoff_staging_path().read_text(encoding="utf-8"))
    assert [u["thread"] for u in staged["units"]] == [
        "bandit profiles",
        "recall staging",
    ]
    assert not cli.had_error


def test_staging_onto_a_bare_list_keeps_its_units(cli) -> None:
    """The Stop hook accepts a bare list, so stage adds to one too."""
    path = cli.handoff_staging_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([UNIT]), encoding="utf-8")

    cli.handoff_stage(json.dumps({"units": [dict(UNIT, thread="second")]}))

    staged = json.loads(path.read_text(encoding="utf-8"))
    assert [u["thread"] for u in staged["units"]] == ["bandit profiles", "second"]


def test_a_staged_unit_comes_back_from_recall(cli, tmp_path, monkeypatch) -> None:
    """Stage, let the Stop hook drain it, then ask for it with +recall."""
    cli.handoff_stage(json.dumps({"units": [UNIT]}))

    monkeypatch.setattr(lc, "DATA_ROOT", tmp_path)
    monkeypatch.setattr(lc, "_STAGING_PATH", cli.handoff_staging_path())
    payload = {"hook_event_name": "Stop", "session_id": "staging-e2e"}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
    with pytest.raises(SystemExit):
        lc.main()

    sessions = tmp_path / "data" / "sessions"
    monkeypatch.setattr(recall, "_sessions_dir", lambda: sessions)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(tmp_path))
    injected = recall.prompt_context({"prompt": "what about bandit profiles +recall"})

    assert injected is not None
    assert "bandit profiles: split production and tests profiles" in injected
    assert not cli.handoff_staging_path().exists()


def test_the_skill_stages_through_the_cli() -> None:
    """The capture step names the command, not a relative path to write."""
    skill = (_PLUGIN_ROOT / "skills" / "session-handoff" / "SKILL.md").read_text(
        encoding="utf-8"
    )

    assert 'memory_palace_cli.py" handoff stage' in skill
    assert "Write them to `data/state/handoff_units.json`" not in skill
