"""`python -m tome.channels.triz analyze` runs the TRIZ workflow in one call.

The triz skill and the triz-analyst agent told the model to call
`near_resolutions`, `physical_contradiction`, `separation_strategies` and
`reformulation_probes`, but named no command, and the agent had no shell.
No code called the three ADR-0026 functions outside tests, so the record
fields the ADR promises were never computed in a real run.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tome.channels import triz

SRC = Path(__file__).resolve().parents[2] / "src"


def _analyze(*args: str) -> dict:
    completed = subprocess.run(
        [sys.executable, "-m", "tome.channels.triz", "analyze", *args],
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def test_each_candidate_carries_the_adr_0026_fields() -> None:
    report = _analyze("--topic", "faster cache with less memory", "--domain", "systems")
    assert report["candidates"]
    for candidate in report["candidates"]:
        assert {"contradiction", "ideality", "physical", "probes"} <= candidate.keys()
        assert len(candidate["probes"]) == 5


def test_a_fallback_candidate_lists_near_resolutions() -> None:
    report = _analyze("--topic", "zzqx wobble frobnication", "--domain", "general")
    fallback = [
        c for c in report["candidates"] if c["contradiction"]["matched"] == "fallback"
    ]
    assert fallback
    assert "near_resolutions" in fallback[0]


def test_a_physical_contradiction_gets_separation_axes() -> None:
    report = _analyze("--topic", "faster cache with less memory", "--domain", "systems")
    for candidate in report["candidates"]:
        if candidate["physical"]:
            assert len(candidate["separation"]) == 4
        else:
            assert "separation" not in candidate


def test_usage_error_exits_nonzero() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "tome.channels.triz"],
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 2


PLUGIN = SRC.parent


def test_skill_and_agent_name_the_command_not_bare_functions() -> None:
    """The workflow steps are reachable only through the command."""
    skill = (PLUGIN / "skills" / "triz" / "SKILL.md").read_text()
    agent = (PLUGIN / "agents" / "triz-analyst.md").read_text()
    assert 'PYTHONPATH="${CLAUDE_PLUGIN_ROOT}/src"' in skill
    assert "tome.channels.triz analyze" in skill
    assert "tome.channels.triz analyze" in agent
    for text in (skill, agent):
        assert "near_resolutions(topic)" not in text
        assert "reformulation_probes(contradiction)" not in text


def test_research_passes_the_analysis_to_the_triz_channel_only() -> None:
    """The workflow script has no shell, so the skill runs the command and
    hands its JSON in as `trizAnalysis`; only the triz agent receives it.
    """
    script = (PLUGIN / "workflows" / "research.js").read_text()
    assert "input.trizAnalysis" in script
    assert "c.key === 'triz'" in script
    research = (PLUGIN / "skills" / "research-playbook" / "SKILL.md").read_text()
    assert "tome.channels.triz analyze" in research
    assert "trizAnalysis" in research


def test_analyze_adds_near_resolutions_only_to_fallback_candidates() -> None:
    """
    GIVEN a topic that matches no catalogue keyword and one that does
    WHEN analyze runs in-process on each
    THEN only the fallback candidates carry near_resolutions
    """
    unmatched = triz.analyze("zzqx wobble frobnication", "general")
    matched = triz.analyze("faster cache with less memory", "systems")

    for report in (unmatched, matched):
        for candidate in report["candidates"]:
            is_fallback = candidate["contradiction"].get("matched") == "fallback"
            assert ("near_resolutions" in candidate) is is_fallback
    assert any("near_resolutions" in c for c in unmatched["candidates"])


def test_analyze_adds_four_separation_axes_only_to_physical_candidates() -> None:
    """
    GIVEN a topic that yields a physical contradiction
    WHEN analyze runs in-process
    THEN physical candidates carry four separation strategies and others none
    """
    report = triz.analyze("when to stop a multi-pass search", "architecture")

    physical = [c for c in report["candidates"] if c["physical"]]
    assert physical
    for candidate in report["candidates"]:
        if candidate["physical"]:
            assert len(candidate["separation"]) == 4
        else:
            assert "separation" not in candidate


def test_main_prints_the_analysis_as_json_and_returns_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    GIVEN the analyze subcommand with a topic and domain
    WHEN main dispatches it
    THEN stdout is the analyze report as JSON and the exit code is 0
    """
    exit_code = triz.main(["analyze", "--topic", "faster cache", "--domain", "systems"])

    report = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert (report["topic"], report["domain"]) == ("faster cache", "systems")


def test_main_defaults_the_domain_to_general(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """
    GIVEN the analyze subcommand without --domain
    WHEN main dispatches it
    THEN the report domain is "general"
    """
    triz.main(["analyze", "--topic", "faster cache"])

    assert json.loads(capsys.readouterr().out)["domain"] == "general"


def test_main_rejects_a_missing_subcommand() -> None:
    """
    GIVEN no subcommand
    WHEN main parses the arguments
    THEN argparse exits with status 2
    """
    with pytest.raises(SystemExit) as raised:
        triz.main([])

    assert raised.value.code == 2


# ---------------------------------------------------------------------------
# --depth: the field and query steps the agent could not run
# ---------------------------------------------------------------------------
# The triz-analyst agent was told to pick fields with get_adjacent_fields and
# build queries with build_cross_domain_search_queries, but it has no shell
# and analyze emitted neither. Principle suggestions with application hints
# were promised at deep depth and reached no session either.


def test_analyze_without_depth_omits_fields_queries_and_principles() -> None:
    report = _analyze("--topic", "faster cache with less memory")
    assert "fields" not in report
    for candidate in report["candidates"]:
        assert "queries" not in candidate
        assert "principles" not in candidate


@pytest.mark.parametrize(
    ("depth", "count"), [("light", 1), ("medium", 2), ("deep", 3), ("maximum", 5)]
)
def test_depth_returns_the_adjacent_fields_for_that_depth(
    depth: str, count: int
) -> None:
    report = _analyze(
        "--topic",
        "faster cache with less memory",
        "--domain",
        "algorithm",
        "--depth",
        depth,
    )
    assert report["depth"] == depth
    assert report["fields"] == triz.get_adjacent_fields("algorithm", depth)
    assert len(report["fields"]) == count


def test_depth_gives_each_candidate_the_queries_tome_builds() -> None:
    report = triz.analyze("faster cache with less memory", "algorithm", depth="medium")
    for candidate in report["candidates"]:
        expected = triz.build_cross_domain_search_queries(
            "faster cache with less memory",
            report["fields"],
            candidate["contradiction"],
        )
        assert candidate["queries"] == expected
        assert len(candidate["queries"]) == 2 * len(report["fields"])


@pytest.mark.parametrize(
    ("depth", "has_principles"),
    [
        ("light", False),
        ("medium", False),
        ("deep", True),
        ("maximum", True),
    ],
)
def test_principles_with_application_hints_arrive_from_deep(
    depth: str, has_principles: bool
) -> None:
    report = triz.analyze("faster cache with less memory", "algorithm", depth=depth)
    for candidate in report["candidates"]:
        assert ("principles" in candidate) is has_principles
        if has_principles:
            assert candidate["principles"]
            assert all(p["application"] for p in candidate["principles"])


def test_unknown_depth_is_refused() -> None:
    with pytest.raises(ValueError, match="Unknown depth"):
        triz.analyze("cache", "algorithm", depth="extreme")
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "tome.channels.triz",
            "analyze",
            "--topic",
            "x",
            "--depth",
            "extreme",
        ],
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode != 0


def test_research_playbook_passes_the_session_depth() -> None:
    research = (PLUGIN / "skills" / "research-playbook" / "SKILL.md").read_text()
    assert "--depth <triz_depth>" in research


def test_agent_names_no_function_it_cannot_call() -> None:
    """The agent has no shell, so it reads fields from the JSON instead."""
    agent = (PLUGIN / "agents" / "triz-analyst.md").read_text()
    assert "get_adjacent_fields" not in agent
    assert "build_cross_domain_search_queries" not in agent
    for key in ("`fields`", "`queries`", "`principles`"):
        assert key in agent
