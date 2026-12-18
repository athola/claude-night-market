"""The testing guide's assertion types must not depend on PYTHONHASHSEED.

`list(set(...))` ordered the names by string hash, so the same test file
produced a different JSON list from one run to the next.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

_TEST_CODE = """
import pytest
import unittest

class T(unittest.TestCase):
    def test_a(self):
        assert 1
        self.assertEqual(1, 1)
        self.assertIn(1, [1])
        self.assertTrue(True)
        self.assertFalse(False)
        self.assertIsNone(None)
        with self.assertRaises(ValueError):
            pass
        with pytest.raises(ValueError):
            pass
"""

_PROBE = """
import json, sys
from parseltongue.analysis.testing_guide import TestingGuideSkill
info = TestingGuideSkill()._analyze_test_file(sys.stdin.read())
print(json.dumps(info["assertion_types"]))
"""


def _run(seed: str) -> str:
    return subprocess.run(
        [sys.executable, "-c", _PROBE],
        input=_TEST_CODE,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONHASHSEED": seed},
    ).stdout


@pytest.mark.unit
def test_assertion_types_do_not_depend_on_hash_seed() -> None:
    """Given one test file, then every hash seed yields the same list."""
    outputs = {_run(seed) for seed in ("1", "2", "3", "4", "5", "6", "7", "8")}
    assert len(outputs) == 1
