"""Plugin Makefile targets do what their help says (Makefile review, Dec 2026).

Each test runs the real target, a dry run where only the command line
matters, or a scratch copy of the plugin where the defect needs a broken
tree. Finding ids (MK-A*, MK-B*, MK-C*) are from the 2026-12-19 review.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGINS = ROOT / "plugins"


def _env(**extra: str) -> dict[str, str]:
    environ = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("MAKE", "GIT_")) and k not in ("VIRTUAL_ENV", "UV")
    }
    environ["PATH"] = os.pathsep.join(
        p
        for p in environ["PATH"].split(os.pathsep)
        if not p.startswith(str(ROOT / ".venv"))
    )
    environ.update(extra)
    return environ


def _make(directory: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["make", "--no-print-directory", "-C", str(directory), *args],
        env=_env(**env),
        capture_output=True,
        text=True,
        timeout=600,
        check=False,
    )


def _plan(plugin: str, *args: str, **env: str) -> str:
    result = _make(PLUGINS / plugin, "-n", *args, **env)
    assert result.returncode == 0, result.stderr
    return result.stdout


def _shim(tmp_path: Path, name: str, body: str) -> Path:
    shims = tmp_path / "shims"
    shims.mkdir(exist_ok=True)
    tool = shims / name
    tool.write_text(f"#!/bin/sh\n{body}\n")
    tool.chmod(0o755)
    return shims


def _scratch(tmp_path: Path, plugin: str) -> Path:
    """Copy one plugin, and the shared make config it includes, to tmp."""
    shutil.copytree(
        PLUGINS / "abstract" / "config",
        tmp_path / "plugins" / "abstract" / "config",
    )
    shutil.copytree(
        PLUGINS / plugin,
        tmp_path / "plugins" / plugin,
        ignore=shutil.ignore_patterns(".venv", "__pycache__", ".*_cache"),
    )
    return tmp_path / "plugins" / plugin


# --- shared make config and abstract ---------------------------------


def test_clean_ignores_clean_extra_from_the_environment() -> None:
    """MK-A6: `CLEAN_EXTRA ?=` let an exported value reach `rm -rf`."""
    plan = _plan("conserve", "clean", CLEAN_EXTRA="../../escape")
    assert "../../escape" not in plan
    plan = _plan("conserve", "clean", "CLEAN_EXTRA=../../escape")
    assert "../../escape" not in plan


def test_a_plugin_set_clean_extra_still_reaches_clean() -> None:
    """The guard keeps what a plugin's own Makefile adds."""
    assert "security-report.json" in _plan("sanctum", "clean")


def test_base_mk_carries_no_dead_helper() -> None:
    """MK-A7: file_exists was defined and never called."""
    base = (PLUGINS / "abstract/config/make/base.mk").read_text()
    assert "file_exists" not in base


@pytest.mark.parametrize("target", ["check-changelog", "update-changelog"])
def test_abstract_drops_changelog_targets_that_did_nothing(target: str) -> None:
    """MK-A4: both printed a pointer to a skill and exited 0."""
    result = _make(PLUGINS / "abstract", target)
    assert result.returncode != 0
    assert "Unknown target" in result.stdout


def test_abstract_check_scans_without_the_report_stub() -> None:
    """MK-A1: --report short-circuited --scan, so check could not fail."""
    plan = _plan("abstract", "check")
    assert "abstract_validator.py --scan" in plan
    assert "--report" not in plan


# --- memory-profile and benchmark -------------------------------------

PLUGIN_MAKEFILES = sorted(PLUGINS.glob("*/Makefile"))


@pytest.mark.parametrize("makefile", PLUGIN_MAKEFILES, ids=lambda p: p.parent.name)
def test_no_plugin_defines_memory_profile(makefile: Path) -> None:
    """MK-B10, MK-C2, MK-C3: no function carries @profile, so the target
    printed nothing, and leyline's loop ran update_all_plugins.py and
    tome's ran a network canary. memory_profiler is no dependency either.
    """
    assert not re.search(r"^memory-profile:", makefile.read_text(), re.M)


@pytest.mark.parametrize("makefile", PLUGIN_MAKEFILES, ids=lambda p: p.parent.name)
def test_benchmark_is_not_copied_into_plugin_makefiles(makefile: Path) -> None:
    """MK-A8, MK-C10: eight byte-identical copies, now one in python.mk."""
    assert not re.search(r"^benchmark:", makefile.read_text(), re.M)


def test_benchmark_comes_from_python_mk() -> None:
    """The shared recipe still reaches every python.mk plugin."""
    assert "pytest_benchmark" in _plan("tome", "benchmark")


# --- phantom and oracle ------------------------------------------------


def test_phantom_check_runs_the_quality_gates() -> None:
    """MK-C5: `check` ran a display probe that could not fail, while the
    root help and five siblings mean lint, typecheck and test by it.
    """
    plan = _plan("phantom", "check")
    for gate in ("ruff check", "mypy", "pytest"):
        assert gate in plan
    assert "phantom.cli --check" in _plan("phantom", "check-env")


def test_phantom_clean_keeps_the_venv() -> None:
    """MK-C10: phantom's clean alone deleted .venv in the root clean loop."""
    assert ".venv" not in _plan("phantom", "clean")
    assert ".venv" in _plan("phantom", "distclean")


def test_phantom_honors_a_uv_override() -> None:
    """MK-C9: every phantom recipe called bare `uv`."""
    assert "/opt/uv run" in _plan("phantom", "test", "UV=/opt/uv")


@pytest.mark.parametrize("plugin", ["oracle", "phantom"])
def test_status_exists_for_the_root_status_loop(plugin: str) -> None:
    """MK-C11: root `make status` printed '(status unavailable)' for these."""
    result = _make(PLUGINS / plugin, "status")
    assert result.returncode == 0, result.stdout + result.stderr


# --- conserve and conjure ---------------------------------------------


@pytest.mark.parametrize("plugin", ["conserve", "conjure"])
def test_validate_all_checks_without_rewriting_the_repo(plugin: str) -> None:
    """MK-A2: `pre-commit run --all-files` ran every fixer hook over the
    whole repository from a target named validate.
    """
    plan = _plan(plugin, "validate-all")
    assert "pre-commit run" not in plan
    assert "ruff format --check" in plan


def test_conserve_validate_skills_runs_a_validator() -> None:
    """MK-A3: the loop body was `echo`, so nothing was validated."""
    assert "validate_plugin.py" in _plan("conserve", "validate-skills")


def test_conjure_delegate_test_fails_when_the_registry_crashes(
    tmp_path: Path,
) -> None:
    """MK-A5: a crash inside the `for` word list tested zero services and
    exited 0; set -e does not reach a substitution in a word list.
    """
    body = 'case "$*" in *--list-services*) echo boom >&2; exit 1 ;; esac\nexit 0'
    uv = _shim(tmp_path, "uv", body) / "uv"
    result = _make(PLUGINS / "conjure", "delegate-test", f"UV={uv}")
    assert result.returncode != 0


def test_conjure_test_status_uses_the_shared_selection_helper() -> None:
    """MK-A8: a hand-copied pytest exit-5 block instead of pytest_selection."""
    plan = _plan("conjure", "test-status")
    assert "No tests matched this selection" in plan


PLUGINS_WITH_UV = sorted(p.parent.name for p in PLUGINS.glob("*/Makefile"))
_BARE_UV = re.compile(r"(?<![\w/.-])uv (run|sync|pip|tool|build)\b|command -v uv\b")
_ECHO_TEXT = re.compile(r"echo\s+(\"[^\"]*\"|'[^']*')")


@pytest.mark.parametrize("plugin", PLUGINS_WITH_UV)
def test_plugin_recipes_honor_a_uv_override(plugin: str) -> None:
    """MK-A9, MK-C9: recipes called bare `uv` beside a documented UV.

    Echoed text is stripped rather than the whole line skipped: spec-kit's
    `deps` called bare uv on a line that also echoed a message.
    """
    text = (PLUGINS / plugin / "Makefile").read_text()
    bare = [
        line
        for line in text.splitlines()
        if line.startswith("\t") and _BARE_UV.search(_ECHO_TEXT.sub("", line))
    ]
    assert not bare, bare


def test_conserve_check_reaches_the_overridden_uv(tmp_path: Path) -> None:
    """The override reaches the command line, not only the text."""
    uv = _shim(tmp_path, "uv", "exit 0") / "uv"
    assert f"{uv} pip check" in _plan("conserve", "check", f"UV={uv}")


# --- root Makefile -----------------------------------------------------


def test_root_delegation_resolves_target_from_the_root() -> None:
    """MK-A10: `make abstract-validate-plugin TARGET=plugins/conserve`, the
    form the root help suggests, ran in plugins/abstract and failed with
    'Path does not exist'.
    """
    result = _make(ROOT, "-n", "abstract-validate-plugin", "TARGET=plugins/conserve")
    assert result.returncode == 0, result.stderr
    assert str(PLUGINS / "conserve") in result.stdout


def test_root_makefile_has_no_dead_tool_path() -> None:
    """MK-A11: nothing creates .uv-tools and every recipe calls `uv run`."""
    assert "UV_TOOL_DIR" not in (ROOT / "Makefile").read_text()


def test_prune_plugin_cache_help_names_its_preview() -> None:
    """MK-A12: the one safe mode of a target that deletes was undocumented."""
    result = _make(ROOT, "help")
    line = next(x for x in result.stdout.splitlines() if "prune-plugin-cache" in x)
    assert "DRY_RUN" in line


# --- pensive -----------------------------------------------------------


@pytest.mark.parametrize("target", ["ci", "quality-check"])
def test_pensive_gates_check_formatting_without_rewriting(target: str) -> None:
    """MK-B1: a CI gate that runs `ruff format` passes by editing the tree."""
    plan = _plan("pensive", target)
    assert "format --check" in plan
    assert not re.search(r"ruff format(?! --check)", plan)


@pytest.mark.parametrize("target", ["test-integration", "test-edge-case"])
def test_pensive_marker_selections_report_an_empty_match(target: str) -> None:
    """MK-B5: pytest exits 5 when a marker selects nothing, failing make."""
    assert "No tests matched this selection" in _plan("pensive", target)


def test_pensive_has_no_targets_for_a_command_that_does_not_exist() -> None:
    """MK-B13: /fpf-review has no command or skill file in pensive."""
    text = (PLUGINS / "pensive" / "Makefile").read_text()
    assert "fpf-review" not in text
    assert "Ran 12 documented commands" in text


@pytest.mark.parametrize("target", ["deps-outdated", "install"])
def test_pensive_package_targets_go_through_uv(target: str) -> None:
    """MK-B16: bare pip resolves to whatever pip is first on PATH."""
    plan = _plan("pensive", target)
    assert re.search(r"(^|/)uv pip ", plan, re.M), plan


# --- parseltongue ------------------------------------------------------


@pytest.mark.parametrize(
    ("target", "expected"),
    [("dev-install", "uv sync --group dev"), ("install", "uv sync")],
)
def test_parseltongue_installs_through_uv(target: str, expected: str) -> None:
    """MK-B4: `pip install -e .[dev]` named an extra the project does not
    define; dev dependencies are a dependency group.
    """
    plan = _plan("parseltongue", target)
    assert expected in plan
    assert "pip install" not in plan


# --- memory-palace -----------------------------------------------------


def test_memory_palace_demo_reset_survives_a_space_in_the_path(
    tmp_path: Path,
) -> None:
    """MK-B2: the unquoted store path split at the space."""
    plugin = _scratch(tmp_path / "with space", "memory-palace")
    result = _make(plugin, "demo-reset")
    assert result.returncode == 0, result.stderr
    assert (plugin / ".demo-palaces").is_dir()
    assert not (tmp_path / "with").exists()


@pytest.mark.parametrize("target", ["precommit", "install-hooks"])
def test_memory_palace_hook_targets_detect_the_enclosing_repo(target: str) -> None:
    """MK-B3: `[ -d .git ]` is false in every plugin directory, so both
    targets always skipped.
    """
    assert "git rev-parse --is-inside-work-tree" in _plan("memory-palace", target)


def test_memory_palace_import_honors_source() -> None:
    """MK-B6: help names SOURCE, the recipe read only IMPORT_SRC."""
    plan = _plan("memory-palace", "import", "SOURCE=elsewhere.json")
    assert '--source "elsewhere.json"' in plan


def test_memory_palace_check_imports_the_package() -> None:
    """MK-B7: `check` printed success without importing anything."""
    assert "import memory_palace" in _plan("memory-palace", "check")


def test_memory_palace_has_no_dead_queue_cleanup() -> None:
    """MK-B9: the hook stages captures elsewhere; data/queue is never written."""
    text = (PLUGINS / "memory-palace" / "Makefile").read_text()
    for name in ("QUEUE_DIR", "TEST_UNIT_EXTRA", "clean-queue"):
        assert name not in text


def test_memory_palace_fix_is_the_shared_format() -> None:
    """MK-B17: `fix` duplicated python.mk `format` over a narrower set."""
    assert re.search(
        r"^fix: format\b", (PLUGINS / "memory-palace" / "Makefile").read_text(), re.M
    )


# --- sanctum -----------------------------------------------------------


def test_sanctum_install_hooks_uses_the_repo_config() -> None:
    """MK-B11: the plugin directory has no .pre-commit-config.yaml, so the
    target always told the user to create one.
    """
    plan = _plan("sanctum", "install-hooks")
    assert "git rev-parse --show-toplevel" in plan


def test_sanctum_has_no_demos_for_commands_it_does_not_ship() -> None:
    """MK-B12: /rename, /resume and /pr are not sanctum commands."""
    text = (PLUGINS / "sanctum" / "Makefile").read_text()
    for target in ("demo-rename", "demo-resume", "test-rename", "test-resume"):
        assert f"{target}:" not in text
    assert not re.search(r"^demo-pr:", text, re.M)
    assert "Ran 7 documented commands" in text


def test_sanctum_demo_commit_does_not_pipe_into_head() -> None:
    """MK-B14: under pipefail, head closing early fails printf with SIGPIPE."""
    assert "| head" not in (PLUGINS / "sanctum" / "Makefile").read_text()


# --- scry --------------------------------------------------------------


def test_scry_has_no_coverage_target_over_a_directory_without_python() -> None:
    """MK-B8: --cov=scripts measured gif_demo.sh, which coverage cannot read."""
    result = _make(PLUGINS / "scry", "test-coverage")
    assert result.returncode != 0
    assert "Unknown target" in result.stdout + result.stderr


def test_scry_help_lists_the_shared_targets() -> None:
    """MK-B15: help read only Makefile, hiding the included targets."""
    assert "debug-variables" in _make(PLUGINS / "scry", "help").stdout
    assert "SRC_DIRS := scripts" not in (PLUGINS / "scry" / "Makefile").read_text()


# --- imbue -------------------------------------------------------------


def test_imbue_ci_is_check_all() -> None:
    """MK-B18: ci repeated check-all line for line."""
    text = (PLUGINS / "imbue" / "Makefile").read_text()
    assert re.search(r"^ci: check-all\b", text, re.M)
    assert re.search(r"^demo-validator: validate-plugin\b", text, re.M)


# --- egregore and minister ---------------------------------------------


def test_egregore_test_loop_names_files_that_exist() -> None:
    """MK-C1: tests/test_parallel.py was deleted; pytest exited 4."""
    plan = _plan("egregore", "test-loop")
    paths = re.findall(r"tests/\S+\.py", plan)
    assert paths
    for rel in paths:
        assert (PLUGINS / "egregore" / rel).is_file(), rel
    assert "Parallel:" not in (PLUGINS / "egregore" / "Makefile").read_text()


@pytest.mark.parametrize("command", ["create-issue", "close-issue"])
def test_minister_command_tests_admit_there_are_none(command: str) -> None:
    """MK-C4: the -k selections matched no test, so the target reported
    "No tests matched" and exited 0, which reads as a pass.
    """
    result = _make(PLUGINS / "minister", f"test-{command}")
    assert result.returncode != 0
    assert f"No automated test for /{command}" in result.stdout


# --- leyline -----------------------------------------------------------


def test_leyline_demo_formatting_fails_on_a_long_prose_line(tmp_path: Path) -> None:
    """MK-C6: the demo counted violations, printed the count and exited 0."""
    plugin = _scratch(tmp_path, "leyline")
    skill = plugin / "skills" / "markdown-formatting" / "SKILL.md"
    skill.write_text(skill.read_text() + "\n" + "word " * 30 + "\n")
    result = _make(plugin, "demo-formatting")
    assert result.returncode != 0
    assert "1 violations found" in result.stdout


def test_leyline_demo_formatting_skips_frontmatter() -> None:
    """MK-C6: the long `description:` value counted as a prose violation."""
    result = _make(PLUGINS / "leyline", "demo-formatting")
    assert result.returncode == 0, result.stdout
    assert "0 violations found" in result.stdout


def test_leyline_reinstall_demo_lists_only_plugins() -> None:
    """MK-C13: every directory under plugins/, __pycache__ included, was a row."""
    result = _make(PLUGINS / "leyline", "demo-reinstall-all-plugins")
    assert result.returncode == 0
    assert "MISSING" not in result.stdout
    assert "__pycache__" not in result.stdout


# --- spec-kit and gauntlet ---------------------------------------------


@pytest.mark.parametrize(
    ("target", "skill"),
    [("demo-spec", "spec-writing"), ("demo-tasks", "task-planning")],
)
def test_spec_kit_demos_fail_on_missing_frontmatter(
    tmp_path: Path, target: str, skill: str
) -> None:
    """MK-C7: `grep ... || true` printed nothing and passed."""
    plugin = _scratch(tmp_path, "spec-kit")
    path = plugin / "skills" / skill / "SKILL.md"
    path.write_text(path.read_text().replace("\nname:", "\nlabel:", 1))
    result = _make(plugin, target)
    assert result.returncode != 0
    assert f"[X] {skill} frontmatter" in result.stdout
    assert _make(PLUGINS / "spec-kit", target).returncode == 0


def test_spec_kit_ci_type_checks() -> None:
    """MK-C14: ci ran lint and test but not the configured mypy gate."""
    assert "mypy" in _plan("spec-kit", "ci")


def test_gauntlet_gates_cover_scripts_and_hooks() -> None:
    """MK-C8: SRC_DIRS named scripts/ and hooks/, the gates skipped them."""
    for target in ("lint", "type-check", "security"):
        plan = _plan("gauntlet", target)
        assert "scripts" in plan and "hooks" in plan, target


# --- attune ------------------------------------------------------------


def test_attune_makefile_has_no_leftovers() -> None:
    """MK-C12: a re-declared alias, an orphan comment and a typo'd command."""
    text = (PLUGINS / "attune" / "Makefile").read_text()
    assert "/attune :" not in text
    assert not re.search(r"^typecheck:", text, re.M)
    assert "# Catch-all rule" not in text
    assert "not in shared includes" not in text
    assert _make(PLUGINS / "attune", "-n", "typecheck").returncode == 0


def test_spec_kit_deps_honors_uv(tmp_path: Path) -> None:
    """MK-C10 follow-up: deps called bare `uv` behind a pyproject guard."""
    shims = _shim(tmp_path, "myuv", 'echo "myuv $*"')
    result = _make(PLUGINS / "spec-kit", "deps", UV=str(shims / "myuv"))
    assert result.returncode == 0, result.stderr
    assert "myuv sync" in result.stdout


def test_spec_kit_type_check_covers_scripts() -> None:
    """MK-C8: scripts/tasks_manager.py was outside MYPY_TARGETS."""
    assert "scripts" in _plan("spec-kit", "type-check")
