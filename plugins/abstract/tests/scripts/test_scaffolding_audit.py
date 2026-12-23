"""Scaffolding audit: does a skill earn its context on a frontier model.

The scanner counts what a skill costs (always-on description words, body
words), what it carries that a model cannot derive (paths, commands,
numbers), and the pressure prose bounded-autonomy.md retires. These tests
pin each verdict on a fixture skill, and dogfood the skill itself.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest

PLUGIN = Path(__file__).resolve().parents[2]
REPO = PLUGIN.parents[1]
SKILL_DIR = PLUGIN / "skills" / "scaffolding-audit"


def _load() -> ModuleType:
    path = PLUGIN / "scripts" / "scaffolding_audit.py"
    spec = importlib.util.spec_from_file_location("scaffolding_audit", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["scaffolding_audit"] = module
    spec.loader.exec_module(module)
    return module


audit = _load()


def _skill(root: Path, name: str, body: str, description: str = "Do a thing.") -> Path:
    skill = root / "plugins" / "demo" / "skills" / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: '{description}'\n---\n\n{body}\n"
    )
    return skill


_PRESSURE = """# Demo

## The Iron Law

```
NO RELEASE WITHOUT REVIEW FIRST
```

YOU MUST run this before anything else. NO EXCEPTIONS. If unsure, STOP.

| Thought | Reality |
|---------|---------|
| "This is simple" | Run it anyway. |
"""

_GENERIC = """# Demo

Write clear code. Keep functions small and name things well.
Prefer composition over inheritance and test your work.
"""

_LOCAL = """# Demo

Run `scripts/check.py` before release; it fails above 7661 words.

```bash
python3 scripts/check.py --threshold 3.0
make -s docs-sync-check
```

The gate lives in `tests/test_budget.py` and reads `.claude/rules/x.md`.
"""


class TestVerdicts:
    """Feature: each skill gets one verdict with the evidence behind it."""

    def test_pressure_prose_means_rewrite(self, tmp_path: Path) -> None:
        """GIVEN an Iron Law, a MUST and a rationalization table THEN rewrite."""
        result = audit.audit_skill(_skill(tmp_path, "loud", _PRESSURE), tmp_path)
        assert result["verdict"] == "rewrite"
        kinds = {hit["pattern"] for hit in result["pressure"]}
        assert {
            "caps_decree",
            "you_must",
            "no_exceptions",
            "stop_caps",
            "rationalization_table",
        } <= kinds

    def test_naming_a_rule_is_not_pressure(self, tmp_path: Path) -> None:
        """GIVEN a plain reference to the Iron Law by name THEN no hit.

        The name labels a rule that validators and hooks also use. The
        pressure is the decree that states it, which caps_decree catches.
        """
        body = (
            _LOCAL + "\nThe Iron Law in proof-of-work asks for a failing test first.\n"
        )
        result = audit.audit_skill(_skill(tmp_path, "named", body), tmp_path)
        assert result["pressure"] == []

    def test_stop_as_a_label_is_not_pressure(self, tmp_path: Path) -> None:
        """GIVEN STOP as a zone name or an answer token THEN no hit."""
        body = (
            _LOCAL
            + "\n| 2.5+ | STOP | wrong approach |\n\nIt answers STOP or CONTINUE.\n"
        )
        result = audit.audit_skill(_skill(tmp_path, "label", body), tmp_path)
        assert result["pressure"] == []

    @pytest.mark.parametrize("fence", ["````", "~~~~"])
    def test_a_long_fence_closes_only_at_its_own_length(
        self, tmp_path: Path, fence: str
    ) -> None:
        """GIVEN a block showing a shorter fence THEN only text after it is prose."""
        inner = fence[:3]
        body = (
            f"{fence}markdown\n{inner}bash\nmake x\n{inner}\n"
            f"YOU MUST appear only in code.\n{fence}\n\n"
            f"NO EXCEPTIONS here.\n\n{inner}\nend\n{inner}\n"
        )
        result = audit.audit_skill(_skill(tmp_path, "nested", body), tmp_path)

        assert [h["pattern"] for h in result["pressure"]] == ["no_exceptions"]

    def test_general_practice_with_no_local_facts_means_fold(
        self, tmp_path: Path
    ) -> None:
        """GIVEN advice a frontier model already knows THEN fold or cut."""
        result = audit.audit_skill(_skill(tmp_path, "generic", _GENERIC), tmp_path)
        assert result["local_facts"] < audit.MIN_LOCAL_FACTS
        assert result["verdict"] == "fold"

    def test_local_facts_and_a_consumer_mean_keep(self, tmp_path: Path) -> None:
        """GIVEN paths, commands, numbers and an inbound ref THEN keep."""
        skill = _skill(tmp_path, "local", _LOCAL)
        caller = tmp_path / "plugins" / "demo" / "commands" / "go.md"
        caller.parent.mkdir(parents=True)
        caller.write_text("Run Skill(demo:local) first.\n")
        result = audit.audit_skill(skill, tmp_path)
        assert result["inbound_refs"] == 1
        assert result["local_facts"] >= audit.MIN_LOCAL_FACTS
        assert result["verdict"] == "keep"

    def test_an_unreferenced_skill_is_unrouted(self, tmp_path: Path) -> None:
        """GIVEN local facts but nothing that names the skill THEN unrouted."""
        result = audit.audit_skill(_skill(tmp_path, "local", _LOCAL), tmp_path)
        assert result["inbound_refs"] == 0
        assert result["verdict"] == "unrouted"

    def test_pressure_quoted_in_code_is_not_pressure(self, tmp_path: Path) -> None:
        """GIVEN a pattern inside a code fence or backticks THEN not counted."""
        body = _LOCAL + "\nThe linter flags `YOU MUST`.\n\n```\nNO EXCEPTIONS\n```\n"
        result = audit.audit_skill(_skill(tmp_path, "quoting", body), tmp_path)
        assert result["pressure"] == []

    def test_description_words_are_the_always_on_cost(self, tmp_path: Path) -> None:
        """GIVEN a six-word description THEN six always-on words."""
        skill = _skill(
            tmp_path, "d", _GENERIC, description="One two three four five six."
        )
        assert audit.audit_skill(skill, tmp_path)["description_words"] == 6


class TestCommand:
    """Feature: the script prints one JSON row per skill it finds."""

    def test_a_plugins_directory_expands_to_its_skills(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """GIVEN a plugins dir with two skills THEN two rows, sorted by path."""
        _skill(tmp_path, "loud", _PRESSURE)
        _skill(tmp_path, "generic", _GENERIC)
        code = audit.main(["--root", str(tmp_path), str(tmp_path / "plugins")])
        rows = json.loads(capsys.readouterr().out)
        assert code == 0
        assert [row["skill"] for row in rows] == ["demo:generic", "demo:loud"]


class TestTheSkillItself:
    """Contract: the skill passes its own audit and cites only real things."""

    def test_scaffolding_audit_keeps_itself(self) -> None:
        """The skill has no pressure prose, carries local facts, is routed."""
        result = audit.audit_skill(SKILL_DIR, REPO)
        assert result["pressure"] == []
        assert result["verdict"] == "keep"

    def test_every_cited_path_exists(self) -> None:
        """Backticked repo paths in the skill and its modules resolve."""
        texts = [p.read_text() for p in SKILL_DIR.rglob("*.md")]
        cited = {
            m
            for text in texts
            for m in re.findall(
                r"`((?:plugins|benchmarks|tests|\.claude)/[^`\s]+)`", text
            )
        }
        assert cited, "the skill should cite the files it relies on"
        missing = sorted(c for c in cited if not (REPO / c).exists())
        assert missing == []

    def test_it_bounds_the_benchmark_claim(self) -> None:
        """The benchmark module states that no outcome claim is made yet."""
        text = (SKILL_DIR / "modules" / "benchmark-evidence.md").read_text()
        assert "Codex CLI with GPT models" in text
        assert "does not survive Holm" in text
