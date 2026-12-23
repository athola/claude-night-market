"""Every module, function and subcommand the TRIZ and ideate docs name exists.

The triz-analyst agent once named two functions it had no shell to call,
and the ideate skill named four with no command to reach them. This pins
the docs to code that resolves and commands that run.
"""

from __future__ import annotations

import importlib
import re
import subprocess
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[2]
SRC = PLUGIN / "src"
DOCS = [
    PLUGIN / "skills" / "triz" / "SKILL.md",
    PLUGIN / "skills" / "ideate" / "SKILL.md",
    PLUGIN / "agents" / "triz-analyst.md",
]
_DOTTED = re.compile(r"`(tome(?:\.\w+)+)")
_COMMAND = re.compile(r"python3? -m (tome(?:\.\w+)+) (\w+)")


def _dotted_names() -> list[str]:
    return sorted({m for doc in DOCS for m in _DOTTED.findall(doc.read_text())})


def _commands() -> list[tuple[str, str]]:
    return sorted({m for doc in DOCS for m in _COMMAND.findall(doc.read_text())})


def test_the_docs_name_code_and_commands() -> None:
    assert _dotted_names()
    assert len(_commands()) >= 4


@pytest.mark.parametrize("dotted", _dotted_names())
def test_named_module_or_attribute_resolves(dotted: str) -> None:
    parts = dotted.split(".")
    for cut in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:cut]))
        except ModuleNotFoundError:
            continue
        for attr in parts[cut:]:
            obj = getattr(obj, attr)
        return
    pytest.fail(f"{dotted} does not resolve")


@pytest.mark.parametrize(("module", "sub"), _commands())
def test_named_subcommand_exists(module: str, sub: str) -> None:
    completed = subprocess.run(
        [sys.executable, "-m", module, sub, "--help"],
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr


_MODULE = re.compile(r"modules/[\w-]+\.md")


@pytest.mark.parametrize("doc", DOCS[:2], ids=lambda d: d.parent.name)
def test_named_modules_exist_and_are_declared(doc: Path) -> None:
    text = doc.read_text()
    named = set(_MODULE.findall(text))
    assert named, f"{doc} names no module"
    for module in named:
        assert (doc.parent / module).is_file(), module
        assert f"  - {module}" in text, f"{module} missing from frontmatter"
