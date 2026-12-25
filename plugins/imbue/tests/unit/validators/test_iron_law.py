"""Tests for iron_law Nen Court validator (issue #406).

Feature: Verify tests are committed before implementations.

As the Night Market Flow vow enforcement system
I want a Nen Court validator that audits commit order
So that the Iron Law (no impl without failing test first) graduates
from Soft to Nen Court enforcement.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from _git_repo import git_env


@pytest.fixture
def validator_module():
    """Import iron_law validator via importlib."""
    validators_path = Path(__file__).resolve().parents[3] / "validators"
    module_path = validators_path / "iron_law.py"
    spec = importlib.util.spec_from_file_location("iron_law", module_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["iron_law"] = mod
    spec.loader.exec_module(mod)
    return mod


class TestImplToTestPath:
    """Feature: Map an implementation file to its expected test file.

    As the validator
    I want to derive the test path from an implementation path
    So that I can pair them for commit-order analysis.
    """

    @pytest.mark.unit
    def test_python_src_module_maps_to_tests_dir(self, validator_module):
        """src/foo/bar.py -> tests/foo/test_bar.py."""
        result = validator_module.impl_to_test_paths("src/foo/bar.py")
        assert "tests/foo/test_bar.py" in result

    @pytest.mark.unit
    def test_python_unit_test_path_alternative(self, validator_module):
        """src/foo.py -> tests/unit/test_foo.py is also a valid candidate."""
        result = validator_module.impl_to_test_paths("src/foo.py")
        assert any("test_foo.py" in p for p in result)

    @pytest.mark.unit
    def test_test_file_returns_empty(self, validator_module):
        """A path that is itself a test returns no candidates."""
        result = validator_module.impl_to_test_paths("tests/test_foo.py")
        assert result == []

    @pytest.mark.unit
    def test_non_python_returns_empty(self, validator_module):
        """A markdown or yaml file has no implementation/test pairing."""
        result = validator_module.impl_to_test_paths("docs/readme.md")
        assert result == []


class TestAnalyzeCommitOrder:
    """Feature: Detect impl-before-test violations from commit timestamps.

    As the validator
    I want to compare first-touch timestamps for impl vs. test files
    So that violations can be reported with concrete evidence.
    """

    @pytest.mark.unit
    def test_test_first_then_impl_passes(self, validator_module):
        """Test committed before impl in different commits -> pass."""
        commits = [
            {"sha": "aaa", "ts": 100, "files": ["tests/test_foo.py"]},
            {"sha": "bbb", "ts": 200, "files": ["src/foo.py"]},
        ]
        result = validator_module.analyze_commit_order(commits)
        assert result["verdict"] == "pass"

    @pytest.mark.unit
    def test_impl_first_then_test_violates(self, validator_module):
        """Impl committed before test -> violation."""
        commits = [
            {"sha": "aaa", "ts": 100, "files": ["src/foo.py"]},
            {"sha": "bbb", "ts": 200, "files": ["tests/test_foo.py"]},
        ]
        result = validator_module.analyze_commit_order(commits)
        assert result["verdict"] == "violation"
        ev_files = {ev["impl_file"] for ev in result["evidence"]}
        assert "src/foo.py" in ev_files

    @pytest.mark.unit
    def test_test_and_impl_same_commit_passes(self, validator_module):
        """Both touched in the same commit is acceptable (test-first
        commit could have included both files).
        """
        commits = [
            {
                "sha": "aaa",
                "ts": 100,
                "files": ["src/foo.py", "tests/test_foo.py"],
            },
        ]
        result = validator_module.analyze_commit_order(commits)
        assert result["verdict"] == "pass"

    @pytest.mark.unit
    def test_impl_without_test_inconclusive(self, validator_module):
        """Impl with no matching test in any commit -> inconclusive."""
        commits = [
            {"sha": "aaa", "ts": 100, "files": ["src/foo.py"]},
        ]
        result = validator_module.analyze_commit_order(commits)
        assert result["verdict"] == "inconclusive"
        assert any("no test" in str(ev).lower() for ev in result["evidence"])

    @pytest.mark.unit
    def test_multiple_impls_partial_violation(self, validator_module):
        """Some files comply, one doesn't -> overall violation, with the
        offending file in evidence.
        """
        commits = [
            # foo: test-first (good)
            {"sha": "a", "ts": 100, "files": ["tests/test_foo.py"]},
            {"sha": "b", "ts": 200, "files": ["src/foo.py"]},
            # bar: impl-first (bad)
            {"sha": "c", "ts": 300, "files": ["src/bar.py"]},
            {"sha": "d", "ts": 400, "files": ["tests/test_bar.py"]},
        ]
        result = validator_module.analyze_commit_order(commits)
        assert result["verdict"] == "violation"
        ev_files = {ev["impl_file"] for ev in result["evidence"]}
        assert "src/bar.py" in ev_files
        assert "src/foo.py" not in ev_files

    @pytest.mark.unit
    def test_empty_commits_passes(self, validator_module):
        """Empty range trivially passes."""
        result = validator_module.analyze_commit_order([])
        assert result["verdict"] == "pass"


class TestCliEntry:
    """Feature: Validator runs as a standalone CLI script."""

    @pytest.mark.unit
    def test_main_with_explicit_commits(self, validator_module, capsys):
        """main() with explicit commits payload returns verdict JSON."""
        payload = json.dumps(
            {
                "commits": [
                    {"sha": "a", "ts": 100, "files": ["tests/test_x.py"]},
                    {"sha": "b", "ts": 200, "files": ["src/x.py"]},
                ]
            }
        )
        with patch("sys.stdin", StringIO(payload)):
            with pytest.raises(SystemExit) as exc:
                validator_module.main()
        assert exc.value.code == 0
        out = json.loads(capsys.readouterr().out)
        assert out["verdict"] == "pass"

    @pytest.mark.unit
    def test_main_violation_exits_one(self, validator_module, capsys):
        payload = json.dumps(
            {
                "commits": [
                    {"sha": "a", "ts": 100, "files": ["src/x.py"]},
                    {"sha": "b", "ts": 200, "files": ["tests/test_x.py"]},
                ]
            }
        )
        with patch("sys.stdin", StringIO(payload)):
            with pytest.raises(SystemExit) as exc:
                validator_module.main()
        assert exc.value.code == 1
        out = json.loads(capsys.readouterr().out)
        assert out["verdict"] == "violation"

    @pytest.mark.unit
    def test_main_inconclusive_exit_two(self, validator_module, capsys):
        payload = json.dumps(
            {"commits": [{"sha": "a", "ts": 100, "files": ["src/x.py"]}]}
        )
        with patch("sys.stdin", StringIO(payload)):
            with pytest.raises(SystemExit) as exc:
                validator_module.main()
        assert exc.value.code == 2
        out = json.loads(capsys.readouterr().out)
        assert out["verdict"] == "inconclusive"

    @pytest.mark.unit
    def test_main_malformed_input_inconclusive(self, validator_module, capsys):
        with patch("sys.stdin", StringIO("not json")):
            with pytest.raises(SystemExit) as exc:
                validator_module.main()
        assert exc.value.code == 2


class TestImplToTestPathInMonorepo:
    """Feature: a plugin's tests live under the plugin root, not the repo root."""

    @pytest.mark.unit
    def test_src_layout_inside_plugin_maps_to_plugin_tests(self, validator_module):
        """plugins/p/src/p/foo.py -> plugins/p/tests/p/test_foo.py."""
        result = validator_module.impl_to_test_paths("plugins/p/src/p/foo.py")
        assert "plugins/p/tests/p/test_foo.py" in result
        assert "plugins/p/tests/unit/p/test_foo.py" in result

    @pytest.mark.unit
    def test_hook_script_maps_to_plugin_tests_dir(self, validator_module):
        """plugins/p/hooks/guard.py -> plugins/p/tests/test_guard.py."""
        result = validator_module.impl_to_test_paths("plugins/p/hooks/guard.py")
        assert "plugins/p/tests/test_guard.py" in result
        assert "plugins/p/tests/unit/test_guard.py" in result


def _git_repo(root: Path) -> Path:
    """A repo whose `feature` branch commits src/x.py before its test."""

    def git(*args: str, ts: int | None = None) -> None:
        dates = {}
        if ts is not None:
            dates = {
                "GIT_AUTHOR_DATE": f"@{ts} +0000",
                "GIT_COMMITTER_DATE": f"@{ts} +0000",
            }
        subprocess.run(
            ["git", *args],
            cwd=root,
            env=git_env(root.parent, **dates),
            check=True,
            capture_output=True,
        )

    root.mkdir()
    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "base", ts=1_700_000_000)
    git("checkout", "-q", "-b", "feature")
    root.joinpath("src").mkdir()
    root.joinpath("src/x.py").write_text("x = 1\n")
    git("add", "src/x.py")
    git("commit", "-q", "-m", "impl", ts=1_700_000_100)
    root.joinpath("tests").mkdir()
    root.joinpath("tests/test_x.py").write_text("def test_x(): pass\n")
    git("add", "tests/test_x.py")
    git("commit", "-q", "-m", "test", ts=1_700_000_200)
    return root


class TestGitLogMode:
    """Feature: audit a real branch without hand-built commit JSON.

    The stdin contract needed a caller to assemble ``{sha, ts, files}``
    records, and nothing in the repository did, so the validator was
    documented but never run. ``--git-log`` reads the same records from
    piped ``git log`` output.
    """

    @staticmethod
    def _log(repo: Path, module) -> str:
        return subprocess.run(
            ["git", *module.GIT_LOG_ARGS, "main..feature"],
            cwd=repo,
            env=git_env(repo.parent),
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    @pytest.mark.unit
    def test_parse_git_log_reads_files_in_order(self, validator_module, tmp_path):
        repo = _git_repo(tmp_path / "repo")
        commits = validator_module.parse_git_log(self._log(repo, validator_module))
        assert [c["files"] for c in commits] == [["src/x.py"], ["tests/test_x.py"]]
        assert commits[0]["ts"] == 1_700_000_100

    @pytest.mark.unit
    def test_git_log_cli_reports_impl_before_test(self, validator_module, tmp_path):
        repo = _git_repo(tmp_path / "repo")
        script = Path(__file__).resolve().parents[3] / "validators" / "iron_law.py"
        result = subprocess.run(
            [sys.executable, str(script), "--git-log"],
            input=self._log(repo, validator_module),
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        assert json.loads(result.stdout)["verdict"] == "violation"

    @pytest.mark.unit
    def test_unreadable_git_log_is_inconclusive(self):
        script = Path(__file__).resolve().parents[3] / "validators" / "iron_law.py"
        result = subprocess.run(
            [sys.executable, str(script), "--git-log"],
            input="\x1enot-a-commit-line\n",
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 2
        assert json.loads(result.stdout)["verdict"] == "inconclusive"


@pytest.mark.unit
def test_same_second_commits_keep_their_order(validator_module) -> None:
    """Two commits in one second compared equal, so impl-first passed."""
    result = validator_module.analyze_commit_order(
        [
            {"sha": "a", "ts": 100, "files": ["src/x.py"]},
            {"sha": "b", "ts": 100, "files": ["tests/test_x.py"]},
        ]
    )
    assert result["verdict"] == "violation"


@pytest.mark.unit
def test_impl_and_test_in_one_commit_pass(validator_module) -> None:
    result = validator_module.analyze_commit_order(
        [{"sha": "a", "ts": 100, "files": ["src/x.py", "tests/test_x.py"]}]
    )
    assert result["verdict"] == "pass"


@pytest.mark.unit
@pytest.mark.parametrize("stdin", ["", "\x1e\n"])
def test_git_log_mode_without_commits_is_inconclusive(stdin: str) -> None:
    """A bad range gives git log no output; that read as a clean pass."""
    script = Path(__file__).resolve().parents[3] / "validators" / "iron_law.py"
    result = subprocess.run(
        [sys.executable, str(script), "--git-log"],
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert json.loads(result.stdout)["verdict"] == "inconclusive"
