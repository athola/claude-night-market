"""Tests for moving an install from claude-night-market to night-market-flow.

Claude Code cannot rename a marketplace. Uninstalling a plugin, or removing
its marketplace, deletes the plugin's data directory, so the script copies
the data before it touches either. These run the script against a stand-in
``claude`` that keeps the same rules.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "migrate_marketplace.py"
OLD, NEW = "claude-night-market", "night-market-flow"

FAKE_CLAUDE = """#!{python}
import json, os, shutil, sys
from pathlib import Path
home = Path(os.environ["CLAUDE_CONFIG_DIR"]); state = home / "state.json"
s = json.loads(state.read_text()); a = sys.argv[1:]
with open(home / "calls.log", "a") as log: log.write(" ".join(a) + "\\n")
data = home / "plugins" / "data"
def drop(pid): shutil.rmtree(data / pid.replace("@", "-"), ignore_errors=True)
known = home / "plugins" / "known_marketplaces.json"
if a[:3] == ["plugin", "list", "--json"]: print(json.dumps(s["plugins"]))
elif a[:3] == ["plugin", "marketplace", "update"]: pass
elif a[:2] == ["plugin", "uninstall"]:
    pid = a[-1]
    s["plugins"] = [p for p in s["plugins"] if p["id"] != pid]
    if "--keep-data" not in a: drop(pid)
elif a[:3] == ["plugin", "marketplace", "remove"]:
    for p in [p for p in s["plugins"] if p["id"].endswith("@" + a[3])]: drop(p["id"])
    s["plugins"] = [p for p in s["plugins"] if not p["id"].endswith("@" + a[3])]
    k = json.loads(known.read_text()); del k[a[3]]; known.write_text(json.dumps(k))
elif a[:3] == ["plugin", "marketplace", "add"]:
    known.write_text(json.dumps({{"night-market-flow": {{"source": a[3]}}}}))
elif a[:2] == ["plugin", "install"]:
    if a[-1] == os.environ.get("FAIL_INSTALL"): print("boom", file=sys.stderr); sys.exit(1)
    s["plugins"].append({{"id": a[-1], "scope": "user", "enabled": True}})
elif a[:2] == ["plugin", "disable"]:
    for p in s["plugins"]:
        if p["id"] == a[-1]: p["enabled"] = False
state.write_text(json.dumps(s))
"""


class Install:
    """A throwaway Claude config directory with the old marketplace in it."""

    def __init__(self, tmp_path: Path) -> None:
        self.home = tmp_path / "config"
        self.data = self.home / "plugins" / "data"
        self.repo = tmp_path / "checkout"
        (self.repo / ".claude-plugin").mkdir(parents=True)
        self.name_repo(NEW)
        self.data.mkdir(parents=True)
        self.known = self.home / "plugins" / "known_marketplaces.json"
        self.source({"source": "github", "repo": "athola/claude-night-market"})
        self.plugins(("memory-palace", True), ("herald", False))
        bin_dir = tmp_path / "bin"
        bin_dir.mkdir()
        fake = bin_dir / "claude"
        fake.write_text(FAKE_CLAUDE.format(python=sys.executable))
        fake.chmod(0o755)
        self.env = {
            "PATH": f"{bin_dir}:/usr/bin:/bin",
            "HOME": str(tmp_path),
            "CLAUDE_CONFIG_DIR": str(self.home),
        }

    def name_repo(self, name: str) -> None:
        (self.repo / ".claude-plugin" / "marketplace.json").write_text(
            json.dumps({"name": name})
        )

    def source(self, source: dict) -> None:
        entry = {"source": source, "installLocation": str(self.repo)}
        self.known.write_text(json.dumps({OLD: entry}))

    def plugins(self, *plugins: tuple[str, bool], scope: str = "user") -> None:
        rows = [
            {"id": f"{name}@{OLD}", "scope": scope, "enabled": on}
            for name, on in plugins
        ]
        rows.append({"id": "other@elsewhere", "scope": "user", "enabled": True})
        (self.home / "state.json").write_text(json.dumps({"plugins": rows}))

    def store(self, plugin: str, text: str, market: str = OLD) -> Path:
        path = self.data / f"{plugin}-{market}" / "data" / "note.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            env={**self.env, **env},
            check=False,
        )

    def installed(self) -> dict[str, bool]:
        rows = json.loads((self.home / "state.json").read_text())["plugins"]
        return {row["id"]: row["enabled"] for row in rows}

    def calls(self) -> list[str]:
        log = self.home / "calls.log"
        return log.read_text().splitlines() if log.exists() else []


@pytest.fixture
def install(tmp_path: Path) -> Install:
    return Install(tmp_path)


def test_the_default_run_changes_nothing(install: Install) -> None:
    install.store("memory-palace", "capture")
    result = install.run()
    assert result.returncode == 0, result.stderr
    assert "--apply" in result.stdout
    assert all("list" in call for call in install.calls())
    assert not (install.data / f"memory-palace-{NEW}").exists()


def test_apply_moves_plugins_and_keeps_their_data(install: Install) -> None:
    """GIVEN an enabled and a disabled plugin, one with saved data
    WHEN the migration is applied
    THEN both are installed from the new marketplace in the same state, the
         data is under the new name, and the old copy is still there
    """
    old = install.store("memory-palace", "capture")
    result = install.run("--apply")
    assert result.returncode == 0, result.stdout + result.stderr
    assert install.installed() == {
        "other@elsewhere": True,
        f"memory-palace@{NEW}": True,
        f"herald@{NEW}": False,
    }
    copied = install.data / f"memory-palace-{NEW}" / "data" / "note.md"
    assert copied.read_text() == "capture"
    assert old.read_text() == "capture"


def test_data_already_under_the_new_name_is_not_overwritten(install: Install) -> None:
    install.store("memory-palace", "old")
    new = install.store("memory-palace", "newer", market=NEW)
    result = install.run("--apply")
    assert result.returncode == 0, result.stderr
    assert new.read_text() == "newer"
    assert "already has data" in result.stdout


def test_a_virtual_environment_is_left_behind(install: Install) -> None:
    """A venv records its own absolute path, so a copy does not run."""
    venv = install.data / f"oracle-{OLD}" / "venv"
    venv.mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
    install.plugins(("oracle", True))
    result = install.run("--apply")
    assert result.returncode == 0, result.stderr
    assert not (install.data / f"oracle-{NEW}" / "venv").exists()
    assert "oracle" in result.stdout
    assert "set up again" in result.stdout


@pytest.mark.parametrize(
    ("source", "added"),
    [
        ({"source": "github", "repo": "athola/claude-night-market"}, f"athola/{NEW}"),
        ({"source": "directory", "path": "/src/night"}, "/src/night"),
        (
            {
                "source": "git",
                "url": "https://github.com/athola/claude-night-market.git",
            },
            f"https://github.com/athola/{NEW}.git",
        ),
        (
            {"source": "github", "repo": "athola/claude-night-market", "ref": "v2"},
            f"athola/{NEW}@v2",
        ),
        (
            {
                "source": "git",
                "url": "https://github.com/athola/claude-night-market.git",
                "ref": "v2",
            },
            f"https://github.com/athola/{NEW}.git#v2",
        ),
        (
            {
                "source": "github",
                "repo": "athola/claude-night-market",
                "sparsePaths": [".claude-plugin", "plugins"],
            },
            f"athola/{NEW} --sparse .claude-plugin plugins",
        ),
    ],
)
def test_the_new_marketplace_uses_the_same_kind_of_source(
    install: Install, source: dict, added: str
) -> None:
    install.source(source)
    assert install.run("--apply").returncode == 0
    assert f"plugin marketplace add {added}" in install.calls()


def test_a_source_setting_it_cannot_carry_over_stops_the_run(install: Install) -> None:
    """Dropping a pin would move the user to code they did not choose."""
    install.source(
        {"source": "github", "repo": "athola/claude-night-market", "sha": "abc"}
    )
    result = install.run("--apply")
    assert result.returncode == 1
    assert "sha" in result.stderr
    assert not any("uninstall" in c or "remove" in c for c in install.calls())


def test_a_pin_to_an_old_version_is_named(install: Install) -> None:
    install.name_repo(OLD)
    install.source(
        {"source": "github", "repo": "athola/claude-night-market", "ref": "v1.11.0"}
    )
    result = install.run("--apply")
    assert result.returncode == 1
    assert "pinned to v1.11.0" in result.stderr


def test_auto_update_is_reported(install: Install) -> None:
    known = json.loads(install.known.read_text())
    known[OLD]["autoUpdate"] = True
    install.known.write_text(json.dumps(known))
    assert "auto-update" in install.run().stdout


def test_nothing_changes_until_the_source_has_the_new_name(install: Install) -> None:
    """Re-adding a source that still has the old name would strand the install."""
    install.name_repo(OLD)
    result = install.run("--apply")
    assert result.returncode == 1
    assert "still named" in result.stderr
    assert not any("uninstall" in c or "remove" in c for c in install.calls())


def test_a_failed_install_prints_what_is_left(install: Install) -> None:
    old = install.store("memory-palace", "capture")
    result = install.run("--apply", FAIL_INSTALL=f"memory-palace@{NEW}")
    assert result.returncode == 1
    assert f"claude plugin install memory-palace@{NEW}" in result.stderr
    assert f"herald@{NEW}" in install.installed()
    assert old.exists()


def test_a_project_install_is_reported_and_stops_the_run(install: Install) -> None:
    """Removing the marketplace would delete a project install's data too."""
    install.plugins(("herald", True), scope="project")
    result = install.run("--apply")
    assert result.returncode == 1
    assert "project" in result.stderr
    assert not any("remove" in call for call in install.calls())


def test_saved_options_are_named(install: Install) -> None:
    """Options go with the old id, and may hold secrets, so only names print."""
    config = {"pluginConfigs": {f"memory-palace@{OLD}": {"options": {"k": "s3cret"}}}}
    (install.home / "settings.json").write_text(json.dumps(config))
    result = install.run()
    assert "/plugin configure memory-palace" in result.stdout
    assert "s3cret" not in result.stdout


def test_an_install_without_the_old_marketplace_has_nothing_to_do(
    install: Install,
) -> None:
    install.known.write_text(json.dumps({}))
    install.plugins()
    result = install.run("--apply")
    assert result.returncode == 0
    assert "Nothing to migrate" in result.stdout
