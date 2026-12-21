"""The setup script runs by path, the way the skill and Makefile call it.

Kept apart from test_delegation_setup.py, whose autouse fixture replaces
``subprocess.run`` for the whole module and would answer this test's own
child process with a fake.
"""

import subprocess
import sys
from pathlib import Path


class TestRunAsAFile:
    """The documented entry point is the script path, not ``-m``."""

    def test_the_script_runs_by_path_from_the_plugin_root(self) -> None:
        """`python scripts/delegation_setup.py` resolves its package imports.

        Run by path, Python puts ``scripts/`` on ``sys.path`` rather than the
        plugin root, and the ``from scripts...`` imports failed with
        ModuleNotFoundError. The skill and three Makefile targets use this form.

        ``-S`` skips site-packages, where this venv's editable install puts the
        plugin root on the path and hides the failure that a plain ``python3``
        outside the venv hits.
        """
        plugin_root = Path(__file__).resolve().parents[2]
        result = subprocess.run(  # nosec B603
            [sys.executable, "-S", "scripts/delegation_setup.py", "--help"],
            cwd=plugin_root,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert "--available" in result.stdout
