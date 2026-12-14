"""record_skill_improvement.py called in-process.

The subprocess tests in ``test_record_skill_improvement.py`` prove the CLI
end to end but are invisible to coverage and to a debugger. These call the
functions directly, pinning each branch of ref derivation, metric reading
and the queue handoff.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from abstract.improvement_queue import ImprovementQueue
from abstract.skill_versioning import SkillVersionManager

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from record_skill_improvement import (  # noqa: E402 - needs the path above
    current_metrics,
    main,
    skill_ref_for,
)

SKILL = "demo:widget"
# Worst five-run window rate 0.4: gap 0.6.
CRITICAL = [1, 0, 0, 0, 1]


@pytest.fixture
def claude_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point every claude-home lookup at a throwaway directory."""
    home = tmp_path / "home"
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.setenv("CLAUDE_HOME", str(home))
    return home


def _skill_file(root: Path) -> Path:
    skill_file = root / "plugins" / "demo" / "skills" / "widget" / "SKILL.md"
    skill_file.parent.mkdir(parents=True)
    skill_file.write_text("---\nname: widget\ndescription: 'Demo.'\n---\n\n# W\n")
    return skill_file


def _seed_history(home: Path, accuracies: list[int] = CRITICAL) -> None:
    logs = home / "skills" / "logs"
    logs.mkdir(parents=True)
    (logs / ".history.json").write_text(
        json.dumps({SKILL: {"accuracies": accuracies, "durations": []}})
    )


def _queue(home: Path) -> ImprovementQueue:
    return ImprovementQueue(home / "skills" / "improvement-queue.json")


def _write_manifest(root: Path, text: str) -> None:
    manifest = root / "plugins" / "demo" / ".claude-plugin" / "plugin.json"
    manifest.parent.mkdir()
    manifest.write_text(text)


@pytest.mark.unit
def test_skill_ref_is_none_when_file_is_not_named_skill_md(tmp_path: Path) -> None:
    """GIVEN a file under skills/<name>/ not called SKILL.md
    WHEN the ref is derived
    THEN no ref is returned.
    """
    other = tmp_path / "demo" / "skills" / "widget" / "NOTES.md"
    other.parent.mkdir(parents=True)
    other.write_text("x")

    assert skill_ref_for(other) is None


@pytest.mark.unit
def test_skill_ref_is_none_when_parent_directory_is_not_skills(
    tmp_path: Path,
) -> None:
    """GIVEN a SKILL.md whose grandparent is not named skills
    WHEN the ref is derived
    THEN no ref is returned.
    """
    stray = tmp_path / "demo" / "other" / "widget" / "SKILL.md"
    stray.parent.mkdir(parents=True)
    stray.write_text("x")

    assert skill_ref_for(stray) is None


@pytest.mark.unit
def test_skill_ref_falls_back_to_plugin_directory_name_without_manifest(
    tmp_path: Path,
) -> None:
    """GIVEN a plugin with no plugin.json
    WHEN the ref is derived
    THEN the plugin directory name stands in for the manifest name.
    """
    assert skill_ref_for(_skill_file(tmp_path)) == "demo:widget"


@pytest.mark.unit
def test_skill_ref_prefers_manifest_name_over_directory_name(tmp_path: Path) -> None:
    """GIVEN a manifest whose name differs from the directory
    WHEN the ref is derived
    THEN the manifest name wins.
    """
    skill_file = _skill_file(tmp_path)
    _write_manifest(tmp_path, '{"name": "renamed"}')

    assert skill_ref_for(skill_file) == "renamed:widget"


@pytest.mark.unit
def test_skill_ref_ignores_manifest_that_is_not_an_object(tmp_path: Path) -> None:
    """GIVEN a plugin.json holding a JSON list
    WHEN the ref is derived
    THEN the directory name is used instead of crashing.
    """
    skill_file = _skill_file(tmp_path)
    _write_manifest(tmp_path, "[1, 2]")

    assert skill_ref_for(skill_file) == "demo:widget"


@pytest.mark.unit
def test_current_metrics_is_none_without_history_file(claude_home: Path) -> None:
    """GIVEN no history file
    WHEN metrics are read
    THEN None is returned.
    """
    assert current_metrics(SKILL) is None


@pytest.mark.unit
def test_current_metrics_is_none_when_history_is_not_an_object(
    claude_home: Path,
) -> None:
    """GIVEN a history file holding a JSON list
    WHEN metrics are read
    THEN None is returned.
    """
    logs = claude_home / "skills" / "logs"
    logs.mkdir(parents=True)
    (logs / ".history.json").write_text("[1]")

    assert current_metrics(SKILL) is None


@pytest.mark.unit
def test_current_metrics_is_none_when_skill_has_no_accuracies(
    claude_home: Path,
) -> None:
    """GIVEN history that names the skill with an empty accuracy list
    WHEN metrics are read
    THEN None is returned.
    """
    _seed_history(claude_home, [])

    assert current_metrics(SKILL) is None


@pytest.mark.unit
def test_current_metrics_reports_rate_gap_and_run_count(claude_home: Path) -> None:
    """GIVEN five recorded runs
    WHEN metrics are read
    THEN success rate, gap, baseline gap and run count come from them.
    """
    _seed_history(claude_home)

    assert current_metrics(SKILL) == {
        "success_rate": pytest.approx(0.4),
        "stability_gap": pytest.approx(0.6),
        "window_baseline_gap": pytest.approx(0.6),
        "run_count": 5,
    }


@pytest.mark.unit
def test_current_metrics_baseline_window_covers_only_the_last_eval_target_runs(
    claude_home: Path,
) -> None:
    """GIVEN a bad stretch older than the evaluation window
    WHEN metrics are read
    THEN the baseline gap ignores it while the overall gap sees it.
    """
    _seed_history(claude_home, [1] * 5 + [0, 0, 0, 1, 1] + [1] * 10)

    metrics = current_metrics(SKILL)

    assert metrics is not None
    assert metrics["window_baseline_gap"] == pytest.approx(0.0)
    assert metrics["stability_gap"] > 0.0


@pytest.mark.unit
def test_main_versions_and_opens_window_for_queued_skill(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queued skill with history
    WHEN main runs
    THEN the version is bumped and an evaluation window opens.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)
    _queue(claude_home).flag_skill(SKILL, 0.6, "exec-1")

    code = main([str(skill_file), "--summary", "added examples"])

    entry = _queue(claude_home).skills[SKILL]
    assert code == 0
    assert entry.status == "evaluating"
    assert entry.eval_history_start == len(CRITICAL)
    assert "evaluating against baseline gap 0.60" in capsys.readouterr().out


@pytest.mark.unit
def test_main_skips_window_when_queue_file_is_missing(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN history but no queue file
    WHEN main runs
    THEN no queue file is created.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)

    code = main([str(skill_file), "--summary", "x"])

    assert code == 0
    assert "not in the improvement queue" in capsys.readouterr().out
    assert not (claude_home / "skills" / "improvement-queue.json").exists()


@pytest.mark.unit
def test_main_skips_window_when_skill_is_absent_from_existing_queue(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queue that tracks a different skill
    WHEN main runs
    THEN this skill is not added to the queue.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)
    _queue(claude_home).flag_skill("demo:other", 0.6, "exec-1")

    code = main([str(skill_file), "--summary", "x"])

    assert code == 0
    assert "not in the improvement queue" in capsys.readouterr().out
    assert SKILL not in _queue(claude_home).skills


@pytest.mark.unit
def test_main_reports_no_history_and_leaves_queue_entry_untouched(
    tmp_path: Path, claude_home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """GIVEN a queued skill with no execution history
    WHEN main runs
    THEN it stays in monitoring and the output says why.
    """
    skill_file = _skill_file(tmp_path)
    _queue(claude_home).flag_skill(SKILL, 0.6, "exec-1")

    code = main([str(skill_file), "--summary", "x"])

    assert code == 0
    assert "no execution history" in capsys.readouterr().out
    assert _queue(claude_home).skills[SKILL].status == "monitoring"


@pytest.mark.unit
def test_main_rejects_path_outside_a_skills_tree_before_editing_it(
    tmp_path: Path, claude_home: Path
) -> None:
    """GIVEN a SKILL.md outside <plugin>/skills/<skill>/
    WHEN main runs
    THEN argparse exits 2 and the file is unchanged.
    """
    stray = tmp_path / "SKILL.md"
    stray.write_text("---\nname: stray\n---\n")

    with pytest.raises(SystemExit) as excinfo:
        main([str(stray), "--summary", "x"])

    assert excinfo.value.code == 2
    assert stray.read_text() == "---\nname: stray\n---\n"


@pytest.mark.unit
def test_main_requires_a_summary(tmp_path: Path, claude_home: Path) -> None:
    """GIVEN no --summary
    WHEN main runs
    THEN argparse exits 2 and the version is not bumped.
    """
    skill_file = _skill_file(tmp_path)

    with pytest.raises(SystemExit) as excinfo:
        main([str(skill_file)])

    assert excinfo.value.code == 2
    assert SkillVersionManager(skill_file).current_version == "1.0.0"


@pytest.mark.unit
def test_version_history_baseline_holds_rate_and_gap_but_not_window_bookkeeping(
    tmp_path: Path, claude_home: Path
) -> None:
    """GIVEN a skill with history
    WHEN main bumps its version
    THEN the recorded baseline has success_rate and stability_gap only.
    """
    skill_file = _skill_file(tmp_path)
    _seed_history(claude_home)

    main([str(skill_file), "--summary", "x"])

    recorded = SkillVersionManager(skill_file).frontmatter["adaptation"][
        "version_history"
    ][-1]["baseline_metrics"]
    assert set(recorded) == {"success_rate", "stability_gap"}
