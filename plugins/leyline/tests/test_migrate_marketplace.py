"""Tests for moving an install from claude-night-market to night-market-flow.

These run the script and its SessionStart hook against a stand-in ``claude``
that keeps the rules measured on Claude Code 2.1.347: a plain uninstall and a
marketplace removal delete a plugin's data, the repository cannot be added
under its new name while the old name is registered, and a plugin that an
enabled one needs cannot be disabled.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "migrate_marketplace.py"
HOOK = ROOT / "hooks" / "marketplace_move.py"
OLD, NEW = "claude-night-market", "night-market-flow"
DAY_S = 86400

FAKE_CLAUDE = '''#!@PYTHON@
"""A stand-in for ``claude plugin`` over a throwaway config directory."""
import json, os, shutil, sys
from pathlib import Path

OLD, NEW = "claude-night-market", "night-market-flow"
home = Path(os.environ["CLAUDE_CONFIG_DIR"])
plugins = home / "plugins"
files = {
    "known": plugins / "known_marketplaces.json",
    "installed": plugins / "installed_plugins.json",
    "settings": home / "settings.json",
}
state = {name: json.loads(path.read_text()) for name, path in files.items()}
known, installed = state["known"], state["installed"]["plugins"]
enabled = state["settings"]["enabledPlugins"]
args = sys.argv[2:]
with open(home / "calls.log", "a") as log:
    log.write(" ".join(args) + "\\n")


def fail(message):
    print(message, file=sys.stderr)
    sys.exit(1)


def delete_data(plugin_id):
    path = plugins / "data" / plugin_id.replace("@", "-")
    path.unlink() if path.is_symlink() else shutil.rmtree(path, ignore_errors=True)


def needs(name):
    return {"herald": ["leyline"]}.get(name, [])


if os.environ.get("FAIL_ON") and os.environ["FAIL_ON"] in " ".join(args):
    fail("boom")
if args[0] == "list":
    rows = [
        {"id": i, "scope": r[0]["scope"], "enabled": enabled.get(i, False)}
        for i, r in installed.items()
    ]
    for row in rows:
        if row["id"] == os.environ.get("BROKEN"):
            row["errors"] = ["failed to load"]
    print(json.dumps(rows))
elif args[:2] == ["marketplace", "update"]:
    if NEW in known:
        fail("corrupted installLocation")
elif args[:2] == ["marketplace", "add"]:
    local = "--scope" in args
    source = args[-1] if local else args[2]
    is_path = source.startswith("/")
    if OLD in known and not (is_path and source != known[OLD]["source"].get("path")):
        fail("collides with the registered marketplace")
    if NEW in state["settings"].get("extraKnownMarketplaces", {}):
        fail("its source does not match its extraKnownMarketplaces entry")
    if not local:
        state["settings"].setdefault("extraKnownMarketplaces", {})[NEW] = source
    known[NEW] = {"source": {"path": source} if is_path else {"repo": source}}
elif args[:2] == ["marketplace", "remove"]:
    for plugin_id in [i for i in installed if i.endswith("@" + args[2])]:
        delete_data(plugin_id)
        del installed[plugin_id]
    del known[args[2]]
elif args[0] == "install":
    name, market = args[-1].split("@")
    if market not in known:
        fail("no marketplace by that name")
    for part in [*needs(name), name]:
        installed.setdefault(part + "@" + market, [{"scope": "user"}])
        enabled.setdefault(part + "@" + market, True)
    pairs = [args[n + 1].split("=", 1) for n, a in enumerate(args) if a == "--config"]
    if pairs:
        configs = state["settings"].setdefault("pluginConfigs", {})
        configs[args[-1]] = {"options": {k: v if v[:1].isalpha() and v not in ("true", "false") else json.loads(v) for k, v in pairs}}
elif args[0] == "disable":
    name, market = args[-1].split("@")
    for other in installed:
        if other.endswith("@" + market) and enabled.get(other):
            if name in needs(other.split("@")[0]):
                fail("still required by " + other)
    enabled[args[-1]] = False
elif args[0] == "uninstall":
    if "--keep-data" not in args:
        delete_data(args[-1])
    del installed[args[-1]]
    enabled.pop(args[-1], None)
for name, path in files.items():
    path.write_text(json.dumps(state[name]))
'''


class Install:
    """A throwaway Claude config directory with the old marketplace in it."""

    def __init__(self, tmp_path: Path) -> None:
        self.home = tmp_path / "config"
        self.state = tmp_path / "state" / NEW
        self.data = self.home / "plugins" / "data"
        self.repo = tmp_path / "checkout"
        self.settings = self.home / "settings.json"
        self.known = self.home / "plugins" / "known_marketplaces.json"
        self.installed_file = self.home / "plugins" / "installed_plugins.json"
        self.data.mkdir(parents=True)
        (self.repo / ".claude-plugin").mkdir(parents=True)
        (self.repo / "plugins").mkdir()
        self.name_repo(NEW)
        self.source({"source": "github", "repo": "athola/claude-night-market"})
        self.plugins({"herald": True, "leyline": True, "scry": False})
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "claude"
        fake.write_text(FAKE_CLAUDE.replace("@PYTHON@", sys.executable))
        fake.chmod(0o755)
        self.env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "HOME": str(tmp_path),
            "XDG_STATE_HOME": str(tmp_path / "state"),
            "CLAUDE_CONFIG_DIR": str(self.home),
            "CLAUDE_PLUGIN_DATA": str(self.data / f"leyline-{OLD}"),
            "CLAUDE_CODE_ENTRYPOINT": "cli",
        }

    def name_repo(self, name: str) -> None:
        offered = [{"name": n} for n in ("herald", "leyline", "scry")]
        (self.repo / ".claude-plugin" / "marketplace.json").write_text(
            json.dumps({"name": name, "plugins": offered})
        )

    def source(self, source: dict, **entry: object) -> None:
        self.known.write_text(
            json.dumps(
                {OLD: {"source": source, "installLocation": str(self.repo), **entry}}
            )
        )

    def plugins(self, plugins: dict[str, bool], scope: str = "user") -> None:
        ids = {f"{name}@{OLD}": on for name, on in plugins.items()}
        rows = {i: [{"scope": scope, "projectPath": "/work"}] for i in ids}
        rows["other@elsewhere"] = [{"scope": "user"}]
        self.installed_file.write_text(json.dumps({"plugins": rows}))
        self.settings.write_text(
            json.dumps({"enabledPlugins": {**ids, "other@elsewhere": True}})
        )

    def store(self, plugin: str, text: str, market: str = OLD) -> Path:
        path = self.data / f"{plugin}-{market}" / "data" / "note.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self._python(SCRIPT, *args, **env)

    def hook(self, **env: str) -> str:
        """Start a session and return the message the user sees."""
        done = self._python(HOOK, **env)
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["systemMessage"] if done.stdout else ""

    def _python(self, path: Path, *args: str, **env: str):
        return subprocess.run(
            [sys.executable, str(path), *args],
            capture_output=True,
            text=True,
            env={**self.env, **env},
            check=False,
        )

    def tomorrow(self) -> None:
        """Make the hook's wait be over."""
        progress = self.state / "progress.json"
        seen = json.loads(progress.read_text())
        # Well past, because WSL sets the clock back by a second or two.
        progress.write_text(json.dumps({**seen, "next": time.time() - 3600}))

    def enabled(self) -> dict[str, bool]:
        ids = json.loads(self.installed_file.read_text())["plugins"]
        states = json.loads(self.settings.read_text())["enabledPlugins"]
        return {i: states[i] for i in ids}

    def calls(self) -> list[str]:
        log = self.home / "calls.log"
        return log.read_text().splitlines() if log.exists() else []

    def changes(self) -> list[str]:
        return [c for c in self.calls() if c.split()[0] != "list" and "update" not in c]


MOVED = {
    "other@elsewhere": True,
    f"herald@{NEW}": True,
    f"leyline@{NEW}": True,
    f"scry@{NEW}": False,
}


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


class TestScript:
    """``migrate_marketplace.py``, run by hand."""

    def test_the_default_run_changes_nothing(self, install: Install) -> None:
        old = install.store("herald", "capture")
        result = install.run()
        assert result.returncode == 0, result.stderr
        assert "--apply" in result.stdout
        assert install.changes() == []
        assert not old.parents[1].is_symlink()

    def test_apply_moves_every_plugin_in_its_state(self, install: Install) -> None:
        result = install.run("--apply")
        assert result.returncode == 0, result.stdout + result.stderr
        assert install.enabled() == MOVED
        assert json.loads(install.known.read_text()) == {
            NEW: {"source": {"repo": f"athola/{NEW}"}}
        }
        assert not (install.state / "stage").exists()

    def test_both_names_reach_the_same_data(self, install: Install) -> None:
        """A session still open under the old name keeps writing to it."""
        old = install.store("herald", "capture")
        assert install.run("--apply").returncode == 0
        new = install.data / f"herald-{NEW}" / "data" / "note.md"
        assert new.read_text() == "capture"
        old.write_text("written by an open session")
        assert new.read_text() == "written by an open session"

    def test_a_plugin_with_no_data_yet_is_linked_too(self, install: Install) -> None:
        """An open session can write its first file after the move."""
        assert install.run("--apply").returncode == 0
        install.store("leyline", "first")
        assert (install.data / f"leyline-{NEW}" / "data" / "note.md").exists()

    def test_data_under_both_names_is_left_alone(self, install: Install) -> None:
        old = install.store("herald", "old")
        new = install.store("herald", "newer", market=NEW)
        result = install.run("--apply")
        assert result.returncode == 0, result.stderr
        assert (old.read_text(), new.read_text()) == ("old", "newer")
        assert "both names hold data" in result.stdout

    def test_saved_options_move(self, install: Install) -> None:
        settings = json.loads(install.settings.read_text())
        options = {"star_repo": False}
        settings["pluginConfigs"] = {f"leyline@{OLD}": {"options": options}}
        install.settings.write_text(json.dumps(settings))
        assert install.run("--apply").returncode == 0
        moved = json.loads(install.settings.read_text())["pluginConfigs"]
        assert moved[f"leyline@{NEW}"] == {"options": options}

    def test_a_plugin_and_the_one_it_needs_are_both_disabled(
        self, install: Install
    ) -> None:
        """The first disable is refused while the other plugin is enabled."""
        install.plugins({"leyline": False, "herald": False})
        assert install.run("--apply").returncode == 0
        states = install.enabled()
        assert states[f"leyline@{NEW}"] is states[f"herald@{NEW}"] is False

    @pytest.mark.parametrize(
        ("source", "added"),
        [
            (
                {"source": "github", "repo": "athola/claude-night-market"},
                f"athola/{NEW}",
            ),
            ({"source": "directory", "path": "/src/night"}, "/src/night"),
            (
                {
                    "source": "git",
                    "url": "https://h.test/athola/claude-night-market.git",
                },
                f"https://h.test/athola/{NEW}.git",
            ),
            (
                {"source": "github", "repo": f"athola/{OLD}", "ref": "v2"},
                f"athola/{NEW}@v2",
            ),
            (
                {"source": "git", "url": f"https://h.test/a/{OLD}.git", "ref": "v2"},
                f"https://h.test/a/{NEW}.git#v2",
            ),
            (
                {
                    "source": "github",
                    "repo": f"athola/{OLD}",
                    "sparsePaths": ["a", "b"],
                },
                f"athola/{NEW} --sparse a b",
            ),
        ],
    )
    def test_the_source_and_its_pin_carry_over(
        self, install: Install, source: dict, added: str
    ) -> None:
        install.source(source)
        result = install.run("--apply")
        assert result.returncode == 0, result.stderr
        assert install.calls()[-2] == f"marketplace add {added}"

    @pytest.mark.parametrize(
        ("prepare", "said"),
        [
            (lambda i: i.name_repo(OLD), "still named"),
            (
                lambda i: i.source({"source": "github", "repo": "a/b", "sha": "abc"}),
                "sha",
            ),
            (lambda i: i.plugins({"herald": True}, scope="project"), "/work"),
            (lambda i: i.plugins({"retired": True}), "retired"),
        ],
        ids=["not-renamed-yet", "unknown-setting", "project-install", "plugin-gone"],
    )
    def test_what_it_cannot_finish_it_does_not_start(
        self, install: Install, prepare, said: str
    ) -> None:
        prepare(install)
        before = install.enabled()
        result = install.run("--apply")
        assert result.returncode == 1
        assert said in result.stderr
        assert install.changes() == []
        assert install.enabled() == before

    def test_a_pin_from_before_the_rename_is_named(self, install: Install) -> None:
        install.name_repo(OLD)
        install.source({"source": "github", "repo": f"a/{OLD}", "ref": "v1.11.0"})
        assert "pinned to v1.11.0" in install.run("--apply").stderr

    def test_an_old_plugin_stays_until_its_new_one_loads(
        self, install: Install
    ) -> None:
        result = install.run("--apply", BROKEN=f"herald@{NEW}")
        assert result.returncode == 1
        assert f"herald@{OLD}" in install.enabled()
        assert OLD in json.loads(install.known.read_text())

    @pytest.mark.parametrize(
        "step",
        [
            "marketplace add --scope",
            f"install herald@{NEW}",
            "disable",
            f"uninstall --keep-data leyline@{OLD}",
            "marketplace remove",
            f"marketplace add athola/{NEW}",
        ],
    )
    def test_a_run_that_stops_anywhere_can_be_finished(
        self, install: Install, step: str
    ) -> None:
        """GIVEN a move that fails at one step
        THEN every plugin is still installed under one name with its data
        AND running it again finishes the move
        """
        install.store("herald", "capture")
        assert install.run("--apply", FAIL_ON=step).returncode == 1
        names = {i.split("@")[0] for i in install.enabled()}
        assert {"herald", "leyline", "scry"} <= names
        data = [install.data / f"herald-{m}" / "data" / "note.md" for m in (OLD, NEW)]
        assert "capture" in [p.read_text() for p in data if p.exists()]

        result = install.run("--apply")
        assert result.returncode == 0, result.stderr
        assert install.enabled() == MOVED
        assert data[1].read_text() == "capture"

    def test_a_second_run_has_nothing_to_do(self, install: Install) -> None:
        install.run("--apply")
        result = install.run("--apply")
        assert result.returncode == 0
        assert "Nothing to migrate" in result.stdout

    def test_two_runs_do_not_overlap(self, install: Install) -> None:
        install.state.mkdir(parents=True)
        (install.state / "lock").write_text(str(os.getpid()))
        result = install.run("--apply")
        assert result.returncode == 1
        assert "Another run" in result.stderr
        assert install.enabled()[f"herald@{OLD}"]

    def test_a_lock_left_by_a_killed_run_is_taken_over(self, install: Install) -> None:
        dead = subprocess.Popen([sys.executable, "-c", ""])
        dead.wait()
        install.state.mkdir(parents=True)
        (install.state / "lock").write_text(str(dead.pid))
        assert install.run("--apply").returncode == 0

    def test_an_old_lock_is_taken_over_whoever_has_its_pid(
        self, install: Install
    ) -> None:
        """A pid is reused after a restart."""
        install.state.mkdir(parents=True)
        lock = install.state / "lock"
        lock.write_text(str(os.getpid()))
        os.utime(lock, (1, 1))
        assert install.run("--apply").returncode == 0

    def test_a_missing_claude_is_named(self, install: Install) -> None:
        result = install.run("--apply", PATH="/nonexistent")
        assert result.returncode == 1
        assert "not on PATH" in result.stderr

    def test_auto_update_is_reported(self, install: Install) -> None:
        install.source({"source": "github", "repo": f"athola/{OLD}"}, autoUpdate=True)
        assert "Auto-update" in install.run("--apply").stdout

    def test_a_failed_install_leaves_no_disabled_plugin_on(
        self, install: Install
    ) -> None:
        """The run stops there, and may not be repeated for a long time."""
        result = install.run("--apply", FAIL_ON=f"install herald@{NEW}")
        assert result.returncode == 1
        assert "boom" in result.stderr
        assert install.enabled()[f"scry@{NEW}"] is False

    @pytest.mark.parametrize(
        "other",
        [
            {"source": "github", "repo": f"someone-else/{NEW}"},
            {"source": "github", "repo": f"athola/{NEW}", "ref": "v2"},
        ],
        ids=["another-repository", "another-ref"],
    )
    def test_the_new_name_must_come_from_the_same_source(
        self, install: Install, other: dict
    ) -> None:
        """GIVEN a marketplace already added under the new name
        WHEN it is not the renamed source
        THEN nothing is installed from it
        """
        known = json.loads(install.known.read_text())
        known[NEW] = {"source": other, "installLocation": "/elsewhere"}
        install.known.write_text(json.dumps(known))
        result = install.run("--apply")
        assert result.returncode == 1
        assert "different source" in result.stderr
        assert install.changes() == []

    def test_the_same_source_under_the_new_name_is_used(self, install: Install) -> None:
        known = json.loads(install.known.read_text())
        known[NEW] = {"source": {"source": "github", "repo": f"athola/{NEW}"}}
        install.known.write_text(json.dumps(known))
        result = install.run("--apply")
        assert result.returncode == 0, result.stderr
        assert install.enabled() == MOVED

    def test_credentials_are_not_printed(self, install: Install) -> None:
        """The hook keeps this output in a log file."""
        url = f"https://me:s3cret@h.test/a/{OLD}.git"
        install.source({"source": "git", "url": url})
        settings = json.loads(install.settings.read_text())
        settings["pluginConfigs"] = {f"leyline@{OLD}": {"options": {"key": "t0ken"}}}
        install.settings.write_text(json.dumps(settings))
        for step in ("install --config", "marketplace add https"):
            result = install.run("--apply", FAIL_ON=step)
            assert result.returncode == 1
            assert "boom" in result.stderr
            assert "s3cret" not in result.stdout + result.stderr
            assert "t0ken" not in result.stdout + result.stderr

    def test_only_the_user_can_read_its_files(self, install: Install) -> None:
        """They hold the marketplace URL and a copy of the user's settings."""
        install.state.mkdir(parents=True, mode=0o755)
        install.run("--apply")
        assert install.state.stat().st_mode & 0o077 == 0

    def test_claude_codes_records_are_backed_up(self, install: Install) -> None:
        before = install.settings.read_text()
        install.run("--apply")
        assert (install.state / "backup" / "settings.json").read_text() == before


class TestDataWithoutLinks:
    """Some Windows setups refuse links, so the data is copied instead."""

    @pytest.fixture
    def move(self, install: Install, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
        spec = importlib.util.spec_from_file_location("migrate_without_links", SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(install.home))

        def refuse(*args: object, **kwargs: object) -> None:
            raise OSError("A required privilege is not held by the client")

        monkeypatch.setattr(module.Path, "symlink_to", refuse)
        return module

    def test_the_data_is_copied_and_the_user_is_told(
        self, install: Install, move: ModuleType
    ) -> None:
        old = install.store("oracle", "capture")
        venv = install.data / f"oracle-{OLD}" / "venv"
        venv.mkdir()
        (venv / "pyvenv.cfg").write_text("home = /usr/bin")
        assert "copied" in move.share_data("oracle")
        assert old.read_text() == "capture"
        new = install.data / f"oracle-{NEW}"
        assert (new / "data" / "note.md").read_text() == "capture"
        assert not (new / "venv").exists(), "a virtual environment cannot be moved"

    def test_a_plugin_with_no_data_needs_no_note(
        self, install: Install, move: ModuleType
    ) -> None:
        assert move.share_data("herald") is None

    def test_a_copy_that_was_cut_short_is_made_again(
        self, install: Install, move: ModuleType, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """GIVEN a copy that stopped partway
        WHEN the move runs again
        THEN the new name gets all of the data, not the part that was copied
        """
        install.store("herald", "capture")

        def stop(source: Path, target: Path, **kwargs: object) -> None:
            Path(target).mkdir()
            (Path(target) / "part").write_text("")
            raise KeyboardInterrupt

        with monkeypatch.context() as cut_short:
            cut_short.setattr(move.shutil, "copytree", stop)
            with pytest.raises(KeyboardInterrupt):
                move.share_data("herald")
        move.share_data("herald")
        new = install.data / f"herald-{NEW}"
        assert (new / "data" / "note.md").read_text() == "capture"
        assert not (new / "part").exists()


class TestSessionStart:
    """``marketplace_move.py``, which runs the script without being asked."""

    def _wait_for_the_move(self, install: Install) -> None:
        deadline = time.monotonic() + 30
        while not (install.state / "outcome.json").exists():
            assert time.monotonic() < deadline, (install.state / "log.txt").read_text()
            time.sleep(0.05)

    def _wait_for_failures(self, install: Install, count: int) -> None:
        """Wait until the background run that a session started has ended."""
        log = install.state / "log.txt"
        deadline = time.monotonic() + 30
        while log.read_text().count("No longer in the marketplace") < count:
            assert time.monotonic() < deadline, log.read_text()
            time.sleep(0.05)

    def test_it_announces_then_moves_then_reports(self, install: Install) -> None:
        """GIVEN an install under the old name
        WHEN sessions start today, tomorrow, and after the move
        THEN they announce it, start it, and say that it is done
        """
        first = install.hook()
        assert "/leyline:migrate-marketplace" in first
        assert "NIGHT_MARKET_FLOW_NO_MIGRATE" in first
        assert install.hook() == ""
        assert install.changes() == []

        install.tomorrow()
        assert "in the background" in install.hook()
        self._wait_for_the_move(install)
        assert install.enabled() == MOVED

        moved = {"CLAUDE_PLUGIN_DATA": str(install.data / f"leyline-{NEW}")}
        assert "moved 3 plugins" in install.hook(**moved)
        assert install.hook(**moved) == ""

    def test_it_is_registered_where_its_notice_is_visible(self) -> None:
        """GIVEN that Claude Code 2.1.347 shows no message from an async hook
        WHEN the hook is registered
        THEN it is synchronous, so nobody is moved without having been told
        """
        entries = json.loads((ROOT / "hooks" / "hooks.json").read_text())
        hooks = [h for e in entries["hooks"]["SessionStart"] for h in e["hooks"]]
        (ours,) = [h for h in hooks if "marketplace_move.py" in h["command"]]
        assert not ours.get("async")

    @pytest.mark.parametrize(
        "env",
        [
            {"NIGHT_MARKET_FLOW_NO_MIGRATE": "1"},
            {"CI": "true"},
            {"CLAUDE_CODE_HEADLESS": "1"},
            {"CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},
        ],
        ids=lambda env: next(iter(env)),
    )
    def test_it_is_quiet_when_declined_or_unattended(
        self, install: Install, env: dict[str, str]
    ) -> None:
        assert install.hook(**env) == ""
        assert not install.state.exists()

    def test_it_waits_until_the_new_name_has_arrived(self, install: Install) -> None:
        install.name_repo(OLD)
        assert install.hook() == ""

    def test_a_new_install_never_hears_about_it(self, install: Install) -> None:
        install.known.write_text(json.dumps({NEW: {"source": {"repo": "x"}}}))
        env = {"CLAUDE_PLUGIN_DATA": str(install.data / f"leyline-{NEW}")}
        assert install.hook(**env) == ""

    def test_it_finishes_a_move_that_was_cut_short(self, install: Install) -> None:
        """The new leyline picks up where the old one stopped."""
        install.run("--apply", FAIL_ON=f"marketplace add athola/{NEW}")
        env = {"CLAUDE_PLUGIN_DATA": str(install.data / f"leyline-{NEW}")}
        install.hook(**env)
        install.tomorrow()
        install.hook(**env)
        self._wait_for_the_move(install)
        source = json.loads(install.known.read_text())[NEW]["source"]
        assert source == {"repo": f"athola/{NEW}"}

    @pytest.mark.parametrize("name", ["known", "outcome"])
    def test_a_half_written_record_is_left_for_the_next_session(
        self, install: Install, name: str
    ) -> None:
        """A session can open while a move is writing these files."""
        install.state.mkdir(parents=True)
        path = {"known": install.known, "outcome": install.state / "outcome.json"}[name]
        whole = path.read_text() if path.exists() else '{"plugins": 3, "notes": []}'
        path.write_text(whole[: len(whole) // 2])
        assert install.hook() == ""
        path.write_text(whole)
        assert install.hook() != ""

    def test_it_gives_up_after_three_tries(self, install: Install) -> None:
        install.plugins({"retired": True})
        install.hook()
        said = []
        for attempt in range(1, 6):
            install.tomorrow()
            said.append(install.hook())
            self._wait_for_failures(install, min(attempt, 3))
        assert ["background" in s for s in said] == [True] * 3 + [False] * 2
        assert "still work" in said[3]
        assert said[4] == ""
