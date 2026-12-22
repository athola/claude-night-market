"""The manifest command line the orchestrator drives the pipeline with.

``agents/orchestrator.md`` and the summon playbook describe the work in
``scripts/manifest.py`` (pick the next item, advance it, record a
failure, count sessions). These tests run that entry point, and pin the
defect that made it unsafe to use: a load and save dropped every key
the dataclasses did not model, which erased the run mode.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from _manifest_utils import has_active_work
from manifest import Manifest, load_manifest, main, save_manifest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "manifest.py"


def _write(path: Path, data: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))
    return path


class TestRoundTripKeepsWhatItDoesNotModel:
    """A load and save writes back every key the dataclasses skip."""

    def test_run_mode_and_item_keys_survive_a_save(self, tmp_path: Path) -> None:
        path = _write(
            tmp_path / "m.json",
            {
                "project_dir": "/p",
                "mode": "bounded",
                "indefinite": False,
                "time_window": "2d",
                "started_at": "2026-12-01T00:00:00+00:00",
                "work_items": [
                    {"id": "wrk_001", "source": "prompt", "source_ref": "x", "pr": 7}
                ],
            },
        )
        save_manifest(load_manifest(path), path)
        data = json.loads(path.read_text())
        assert data["mode"] == "bounded"
        assert data["indefinite"] is False
        assert data["time_window"] == "2d"
        assert data["started_at"] == "2026-12-01T00:00:00+00:00"
        assert data["work_items"][0]["pr"] == 7

    def test_an_items_keyed_manifest_loads_its_items(self, tmp_path: Path) -> None:
        path = _write(
            tmp_path / "m.json",
            {
                "project_dir": "/p",
                "items": [{"id": "wrk_001", "source": "prompt", "source_ref": "x"}],
            },
        )
        manifest = load_manifest(path)
        assert [i.id for i in manifest.work_items] == ["wrk_001"]
        assert "items" not in manifest.to_dict()


def test_advance_fails_an_item_on_an_unknown_stage() -> None:
    manifest = Manifest(project_dir="/p")
    item = manifest.add_work_item("prompt", "x")
    item.pipeline_stage = "deploy"
    manifest.advance(item.id)
    assert item.status == "failed"
    assert "deploy" in (item.failure_reason or "")


class TestMain:
    """The subcommands the orchestrator and summon playbook name."""

    def test_init_records_the_run_mode(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / ".egregore" / "manifest.json"
        argv = ["--manifest", str(path), "init", "--project-dir", str(tmp_path)]
        rc = main([*argv, "--prompt", "Refactor auth", "--issue", "42", "--bounded"])
        assert rc == 0
        data = json.loads(path.read_text())
        assert data["mode"] == "bounded"
        assert [i["source_ref"] for i in data["work_items"]] == [
            "Refactor auth",
            "#42",
        ]
        assert json.loads(capsys.readouterr().out)["project_dir"] == str(tmp_path)
        assert main(argv) == 2

    def test_a_step_walk_through_the_cli(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "manifest.json"
        m = ["--manifest", str(path)]
        assert main([*m, "init", "--prompt", "x"]) == 0
        assert json.loads(path.read_text())["indefinite"] is True
        capsys.readouterr()

        assert main([*m, "start-session"]) == 0
        assert json.loads(capsys.readouterr().out) == {"session_count": 1}

        assert main([*m, "next"]) == 0
        assert json.loads(capsys.readouterr().out)["pipeline_step"] == "parse"

        assert main([*m, "advance", "wrk_001"]) == 0
        assert json.loads(capsys.readouterr().out)["pipeline_step"] == "validate"

        for _ in range(3):
            assert main([*m, "fail", "wrk_001", "--reason", "red"]) == 0
        capsys.readouterr()
        assert load_manifest(path).work_items[0].status == "failed"

        assert main([*m, "next"]) == 0
        assert capsys.readouterr().out.strip() == "null"

        argv = ["decide", "wrk_001", "--step", "validate", "--chose", "a", "--why", "b"]
        assert main([*m, *argv]) == 0
        capsys.readouterr()
        assert main([*m, "add", "--source", "github-issue", "--ref", "#9"]) == 0
        assert json.loads(capsys.readouterr().out)["id"] == "wrk_002"

        data = json.loads(path.read_text())
        assert data["session_count"] == 1
        assert data["indefinite"] is True
        assert [h["event"] for h in data["history"]] == [
            "init",
            "advance",
            "fail",
            "fail",
            "fail",
            "add",
        ]

    def test_an_unknown_item_or_missing_manifest_is_an_error(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        path = tmp_path / "manifest.json"
        assert main(["--manifest", str(path), "next"]) == 2
        main(["--manifest", str(path), "init"])
        assert main(["--manifest", str(path), "advance", "wrk_404"]) == 2
        assert "wrk_404" in capsys.readouterr().err


@pytest.mark.parametrize(
    "statuses",
    [["paused"], ["pending"], ["active"], ["completed", "failed"], []],
    ids=lambda s: "-".join(s) or "empty",
)
def test_next_agrees_with_the_stop_hook_on_remaining_work(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], statuses: list[str]
) -> None:
    """A dismissed run leaves items paused; next must resume, not say done."""
    items = [
        {"id": f"wrk_{n:03d}", "source": "prompt", "source_ref": "x", "status": st}
        for n, st in enumerate(statuses, start=1)
    ]
    path = _write(
        tmp_path / "manifest.json", {"project_dir": "/p", "work_items": items}
    )
    hook_sees_work = has_active_work(path)
    assert main(["--manifest", str(path), "next"]) == 0
    picked = json.loads(capsys.readouterr().out)
    assert (picked is not None) == hook_sees_work
    if picked is not None:
        assert picked["status"] == "active"
        assert load_manifest(path).work_items[0].status == "active"


def test_advance_or_fail_on_an_item_that_is_not_active_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    item = {"id": "wrk_001", "source": "prompt", "source_ref": "x", "status": "paused"}
    path = _write(
        tmp_path / "manifest.json", {"project_dir": "/p", "work_items": [item]}
    )
    assert main(["--manifest", str(path), "advance", "wrk_001"]) == 2
    assert main(["--manifest", str(path), "fail", "wrk_001", "--reason", "r"]) == 2
    assert "not active" in capsys.readouterr().err
    assert json.loads(path.read_text()).get("history", []) == []


def test_parallel_commands_keep_every_change(tmp_path: Path) -> None:
    """Each command rewrites the whole file, so an unlocked one drops others."""
    path = _write(
        tmp_path / "manifest.json",
        {
            "project_dir": "/p",
            "work_items": [{"id": "wrk_001", "source": "prompt", "source_ref": "x"}],
        },
    )
    count = 12
    running = [
        subprocess.Popen(
            [sys.executable, str(SCRIPT), "--manifest", str(path)]
            + ["decide", "wrk_001", "--step", f"s{n}", "--chose", "a", "--why", "b"],
            stdout=subprocess.DEVNULL,
        )
        for n in range(count)
    ]
    assert [proc.wait(timeout=60) for proc in running] == [0] * count
    decisions = json.loads(path.read_text())["work_items"][0]["decisions"]
    assert {d["step"] for d in decisions} == {f"s{n}" for n in range(count)}


def test_a_missing_manifest_leaves_no_directory_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / ".egregore" / "manifest.json"
    assert main(["--manifest", str(path), "next"]) == 2
    assert "manifest.json" in capsys.readouterr().err
    assert not path.parent.exists()


def test_the_script_runs_end_to_end(tmp_path: Path) -> None:
    def run(*argv: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *argv],
            capture_output=True,
            text=True,
            cwd=tmp_path,
            check=False,
        )

    assert run("init", "--prompt", "Add JWT", "--bounded").returncode == 0
    advanced = run("advance", "wrk_001")
    assert advanced.returncode == 0, advanced.stderr
    assert json.loads(advanced.stdout)["pipeline_step"] == "validate"
    data = json.loads((tmp_path / ".egregore" / "manifest.json").read_text())
    assert data["mode"] == "bounded"
