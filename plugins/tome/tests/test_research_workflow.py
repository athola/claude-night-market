"""The shipped research workflow must stay loadable, honest, and bounded."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tome.synthesis.merger import CHANNELS_KEY
from tome.synthesis.quality import CANARY_SOURCE, parse_envelope

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = PLUGIN_ROOT / "workflows" / "research.js"
README = PLUGIN_ROOT / "README.md"


def test_workflow_ships_at_the_discovered_location() -> None:
    """GIVEN the plugin as installed.

    WHEN the harness looks for workflows
    THEN it finds one at workflows/ in the plugin root
    """
    assert WORKFLOW.is_file()


def test_meta_is_the_first_statement_and_is_complete() -> None:
    """GIVEN the shipped script.

    WHEN the runtime reads meta
    THEN only comments precede it and it carries name and description
    """
    content = WORKFLOW.read_text()
    match = re.search(r"^export\s+const\s+meta\s*=", content, re.MULTILINE)
    assert match is not None
    for line in content[: match.start()].splitlines():
        stripped = line.strip()
        assert not stripped or stripped.startswith(("//", "/*", "*", "*/"))
    meta = content[match.end() : content.index("\n}\n", match.end())]
    assert "name:" in meta
    assert "description:" in meta


def test_every_channel_routes_to_a_tome_agent_that_exists() -> None:
    """GIVEN a script that names agent types.

    WHEN it dispatches a channel
    THEN the agent it names is one this plugin actually ships
    """
    content = WORKFLOW.read_text()
    named = set(re.findall(r"agentType: 'tome:([a-z-]+)'", content))
    assert named
    shipped = {p.stem for p in (PLUGIN_ROOT / "agents").glob("*.md")}
    assert named <= shipped, f"missing agents: {named - shipped}"


def test_an_empty_channel_is_distinguishable_from_a_broken_one() -> None:
    """GIVEN a channel that returns nothing.

    WHEN the workflow reports coverage
    THEN empty, failed and skipped are separate, with what was searched

    A thin topic and an error must not look alike; that distinction is
    the reason the skill records what each channel searched for.
    """
    content = WORKFLOW.read_text()
    for key in ("empty", "failed", "skipped", "searched"):
        assert f"{key}," in content or f"{key}:" in content


def test_the_readme_states_the_bundled_overlap() -> None:
    """GIVEN a harness that now bundles /deep-research.

    WHEN a reader opens the channel list
    THEN the overlap is stated rather than left to be discovered
    """
    readme = README.read_text()
    assert "/deep-research" in readme
    assert "workflows/research.js" in readme


# --- Named-entity gap fill (coverage gap, 2026-10-05) ----------------------
#
# A run comparing radios ruled Beartooth out without anyone searching for it:
# no channel happened to cover it, and nothing noticed. Entities the skill
# names must each be searched, and any still uncovered must be reported.

_HARNESS = r"""
const fs = require('fs')
const src = fs.readFileSync(process.argv[2], 'utf8').replace('export const meta', 'const meta')
const input = JSON.parse(process.argv[3])
const calls = []
const agent = async (prompt, opts) => {
  calls.push({ label: opts.label, prompt })
  if (opts.label === 'gap-fill') {
    if (process.argv[4] === 'gap-null') return null
    return { searched: 'gap fill', findings: [{ title: 'Beartooth MK2 specs', url: 'https://beartooth.example/mk2', why: 'vendor page' }] }
  }
  const queries = process.argv[4] === 'queries'
    ? [{ query: 'repo:torvalds/linux', source: 'canary', result_count: 1 }, { query: 'meshtastic', source: 'hn', result_count: 1 }]
    : undefined
  return { searched: 'meshtastic reticulum', queries, findings: [{ title: 'Meshtastic range test', url: 'https://x/m', why: 'measured' }] }
}
const parallel = async (fns) => Promise.all(fns.map((f) => f()))
const run = new Function('args', 'agent', 'parallel', 'phase', 'log',
  `return (async () => {${src}})()`)
const logs = []
run(input, agent, parallel, () => {}, (line) => logs.push(line)).then((out) => {
  console.log(JSON.stringify({ out, calls, logs }))
})
"""


def _run_workflow(tmp_path: Path, payload: dict, mode: str = "") -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    harness = tmp_path / "harness.cjs"
    harness.write_text(_HARNESS)
    result = subprocess.run(
        [node, str(harness), str(WORKFLOW), json.dumps(payload), mode],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    return json.loads(result.stdout)


def test_an_unsearched_named_entity_gets_a_gap_fill_search(tmp_path: Path) -> None:
    run = _run_workflow(
        tmp_path,
        {
            "topic": "mesh radios",
            "channels": ["discourse"],
            "entities": ["Meshtastic", "Beartooth"],
        },
    )
    gap = [c for c in run["calls"] if c["label"] == "gap-fill"]
    assert len(gap) == 1
    assert "Beartooth" in gap[0]["prompt"]
    assert "Meshtastic" not in gap[0]["prompt"].split("named options:")[-1]
    titles = [f["title"] for f in run["out"]["findings"]]
    assert "Beartooth MK2 specs" in titles
    assert run["out"]["coverage"]["unsearched"] == []


def test_entities_covered_by_the_channels_need_no_gap_fill(tmp_path: Path) -> None:
    run = _run_workflow(
        tmp_path,
        {"topic": "mesh radios", "channels": ["discourse"], "entities": ["Meshtastic"]},
    )
    assert not [c for c in run["calls"] if c["label"] == "gap-fill"]
    assert run["out"]["coverage"]["unsearched"] == []


def test_an_entity_still_uncovered_is_reported(tmp_path: Path) -> None:
    run = _run_workflow(
        tmp_path,
        {
            "topic": "mesh radios",
            "channels": ["discourse"],
            "entities": ["Beartooth", "goTenna"],
        },
    )
    assert run["out"]["coverage"]["unsearched"] == ["goTenna"]


def test_a_gap_fill_that_returns_nothing_is_a_failure(tmp_path: Path) -> None:
    run = _run_workflow(
        tmp_path,
        {"topic": "mesh radios", "channels": ["discourse"], "entities": ["Beartooth"]},
        mode="gap-null",
    )
    assert run["out"]["coverage"]["failed"] == ["gap-fill"]
    assert run["out"]["coverage"]["unsearched"] == ["Beartooth"]


def test_a_gap_fill_is_reported_as_gap_fill_not_as_a_web_channel(
    tmp_path: Path,
) -> None:
    """The gap search is not a selected channel and must not pose as one."""
    run = _run_workflow(
        tmp_path,
        {"topic": "mesh radios", "channels": ["discourse"], "entities": ["Beartooth"]},
    )
    searched = [row["channel"] for row in run["out"]["coverage"]["searched"]]
    assert searched == ["discourse", "gap-fill"]
    beartooth = next(
        f for f in run["out"]["findings"] if f["title"] == "Beartooth MK2 specs"
    )
    assert beartooth["channels"] == ["gap-fill"]
    assert run["logs"][-1] == "2 findings from 1 of 1 channels, plus a gap fill"


def test_a_short_entity_inside_a_longer_word_is_not_covered(tmp_path: Path) -> None:
    """ "Mesh" inside "meshtastic" is not a search for Mesh.

    The coverage check was a substring test, so a short name ("Go" in
    groups.google.com) counted as covered and never got its gap fill.
    """
    run = _run_workflow(
        tmp_path,
        {"topic": "mesh radios", "channels": ["discourse"], "entities": ["Mesh"]},
    )
    gap = [c for c in run["calls"] if c["label"] == "gap-fill"]
    assert len(gap) == 1
    assert "Mesh" in gap[0]["prompt"].split("named options:")[-1]


def test_an_entity_with_regex_characters_is_matched_literally(tmp_path: Path) -> None:
    run = _run_workflow(
        tmp_path,
        {"topic": "mesh radios", "channels": ["discourse"], "entities": ["C++"]},
    )
    assert [c for c in run["calls"] if c["label"] == "gap-fill"]


def test_description_lists_every_channel_the_script_runs() -> None:
    """GIVEN the channel table in the script.

    WHEN a session reads the workflow description to build its args
    THEN every channel key the script accepts is named there
    Because the description omitted web, a session that read it ran
    the web channel inline instead, with no control.
    """
    content = WORKFLOW.read_text()
    keys = set(re.findall(r"\{\s*key:\s*'(\w+)'", content))
    listed = re.search(r"channels \(([\w|]+)\)", content)
    assert listed is not None
    assert keys == set(listed.group(1).split("|"))


# --- Canary round trip (gap found 2026-12-04, session 50259bc3) ------------
#
# Every retrieval agent ran its positive control, but the workflow schema
# only had room for a free-text ``searched`` string. parse_envelope builds a
# canary record only from a ``queries`` list, so the report called four
# controlled channels uncontrolled.


def test_the_schema_asks_each_agent_for_its_queries_with_the_canary() -> None:
    """GIVEN the schema every channel agent answers in.

    WHEN an agent records its positive control
    THEN there is a queries list for it, and the prompt says to mark it canary
    """
    content = WORKFLOW.read_text()
    schema = content[
        content.index("const FINDINGS") : content.index("phase('Channels')")
    ]
    assert "queries" in schema
    for key in ("query", "source", "result_count"):
        assert key in schema
    assert "source canary" in content


def test_a_workflow_envelope_carries_the_canary_into_parse_envelope(
    tmp_path: Path,
) -> None:
    """GIVEN a channel agent that ran its control and recorded it.

    WHEN the caller feeds the workflow's envelope to parse_envelope
    THEN a canary log comes out, so the channel counts as controlled
    """
    run = _run_workflow(
        tmp_path, {"topic": "mesh radios", "channels": ["discourse"]}, "queries"
    )
    envelopes = run["out"]["envelopes"]
    assert [e["channel"] for e in envelopes] == ["discourse"]
    logs = parse_envelope(envelopes[0])
    assert any(q.source == CANARY_SOURCE for q in logs)
    assert sum(q.result_count for q in logs if q.source != CANARY_SOURCE) == 1


def test_a_workflow_envelope_without_queries_still_counts_its_findings(
    tmp_path: Path,
) -> None:
    """GIVEN an agent that returned findings but no queries list.

    WHEN its envelope is parsed
    THEN the channel reads as productive and uncontrolled, never as empty
    """
    run = _run_workflow(tmp_path, {"topic": "mesh radios", "channels": ["discourse"]})
    logs = parse_envelope(run["out"]["envelopes"][0])
    assert not any(q.source == CANARY_SOURCE for q in logs)
    assert sum(q.result_count for q in logs) == 1


def test_the_playbook_tells_the_caller_to_parse_the_workflow_envelopes() -> None:
    """GIVEN a session whose channels ran through the workflow.

    WHEN the playbook says how to record the query log
    THEN it names the envelopes field and where gap-fill is filed
    """
    playbook = (PLUGIN_ROOT / "skills" / "research-playbook" / "SKILL.md").read_text()
    assert "its\n   result carries `envelopes`" in playbook
    assert "`gap-fill` envelope under `web`" in playbook


def test_the_playbook_carries_each_url_s_channels_into_finding_metadata() -> None:
    """GIVEN the workflow lists every channel that returned a URL
    WHEN the playbook turns workflow findings into Finding objects
    THEN it puts that list under metadata["channels"], the key
    finding_channels reads, so a corroborating channel is not read as empty
    """
    playbook = " ".join(
        (PLUGIN_ROOT / "skills" / "research-playbook" / "SKILL.md").read_text().split()
    )
    assert f'metadata["{CHANNELS_KEY}"]' in playbook
    assert "`channels` list" in playbook
