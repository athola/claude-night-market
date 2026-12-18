"""The extractor agent's documented command must write where the agent reads.

``extractor.py --output`` takes the gauntlet directory and writes
``knowledge.json`` inside it, so a file path there produces
``knowledge.json/knowledge.json``.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path

from extractor import main as extractor_main

AGENT = Path(__file__).resolve().parents[2] / "agents" / "extractor.md"


def _documented_argv() -> list[str]:
    text = AGENT.read_text(encoding="utf-8")
    match = re.search(r"python3 (\S*extractor\.py[^`]*?)\n\s*```", text, re.DOTALL)
    assert match, "extractor.md no longer documents an extractor.py call"
    return shlex.split(match.group(1).replace("\\\n", " "))


def test_agent_runs_the_script_from_the_plugin_root() -> None:
    """The script path resolves wherever the plugin is installed."""
    assert _documented_argv()[0] == "${CLAUDE_PLUGIN_ROOT}/scripts/extractor.py"


def test_agent_output_lands_at_gauntlet_knowledge_json(tmp_path: Path) -> None:
    """Running the documented arguments writes .gauntlet/knowledge.json."""
    target = tmp_path / "src"
    target.mkdir()
    (target / "mod.py").write_text("def f():\n    return 1\n")
    argv = _documented_argv()[1:]
    output = argv[argv.index("--output") + 1]
    argv[argv.index("<target-dir>")] = str(target)
    argv[argv.index("--output") + 1] = str(tmp_path / output)

    assert extractor_main(argv) == 0
    assert (tmp_path / ".gauntlet" / "knowledge.json").is_file()
