"""A cut may change what hooks say. It may not change what they block.

``tests/hook_decisions/baseline.json`` was recorded before any code was
removed. Each test here replays the same payloads at HEAD:

- a hook that still exists decides every payload exactly as it did;
- a hook that no longer exists blocked nothing, in either variant, when
  the baseline was taken;
- every recorded hook blocks on some payload, or ``NEVER_BLOCKS`` names it
  with the reason, so an all-allow record cannot pass vacuously.

To re-record after a deliberate change to a guard, run
``python3 tests/hook_decisions/recorder.py`` and commit the diff with the
reason in the message.
"""

from __future__ import annotations

import json

import pytest

from tests.hook_decisions import recorder

BASELINE = json.loads(recorder.BASELINE.read_text())


@pytest.fixture(scope="module")
def current() -> dict[str, dict[str, dict[str, str]]]:
    return recorder.record()


def test_kept_hooks_decide_as_recorded(current: dict) -> None:
    """Given the baseline, when a surviving hook replays it, then no decision moves."""
    moved = {
        key: {
            variant: {
                label: (BASELINE[key][variant].get(label), outcome)
                for label, outcome in outcomes.items()
                if BASELINE[key][variant].get(label) != outcome
            }
            for variant, outcomes in current[key].items()
        }
        for key in current
        if key in BASELINE
    }
    moved = {k: {v: d for v, d in vs.items() if d} for k, vs in moved.items()}
    assert not {k: v for k, v in moved.items() if v}, moved


def test_removed_hooks_never_blocked(current: dict) -> None:
    """Given a hook gone from HEAD, then the baseline shows it never blocked, asked, or deferred."""
    removed = set(BASELINE) - set(current)
    blocking = sorted(
        key
        for key in removed
        if any(recorder.blocks_anything(BASELINE[key], v) for v in recorder.VARIANTS)
    )
    assert not blocking, f"removed hooks that used to block: {blocking}"


@pytest.mark.parametrize(
    ("hook", "variant"),
    [
        ("plugins/leyline/hooks/noqa_guard.py", "default"),
        ("plugins/abstract/hooks/agent_dispatch_guard.py", "default"),
        ("plugins/imbue/hooks/vow_no_ai_attribution.py", "enforce"),
        ("plugins/imbue/hooks/vow_no_emoji_commits.py", "enforce"),
        ("plugins/imbue/hooks/tdd_bdd_gate.py", "headless"),
    ],
)
def test_payloads_make_known_guards_block(hook: str, variant: str) -> None:
    """Given a guard with a known trigger, then the baseline records at least one block."""
    keys = [k for k in BASELINE if k.endswith("|" + hook)]
    assert keys, f"{hook} missing from the baseline"
    assert any(recorder.blocks_anything(BASELINE[k], variant) for k in keys)


def test_every_recorded_hook_blocks_or_is_exempt() -> None:
    """Given the baseline, then a hook that never blocks is named with a reason.

    Eleven hooks once allowed every payload, so a changed decision in any of
    them passed the replay.
    """
    silent = {
        (key.split("|", 1)[0], key.rsplit("|", 1)[1])
        for key, decisions in BASELINE.items()
        if not any(recorder.blocks_anything(decisions, v) for v in recorder.VARIANTS)
    }
    assert silent == set(recorder.NEVER_BLOCKS)


def test_a_hook_that_blocks_by_return_code_is_recorded() -> None:
    """Given a hook whose ``main`` returns 2, then the source scan finds it."""
    paths = {h.path.name for h in recorder.blocking_hooks()}
    assert "slop_scan_before_post.py" in paths


def test_decision_parser_reads_each_block_shape() -> None:
    """Given each documented block output, then it reduces to block; anything else to allow."""
    deny = {"hookSpecificOutput": {"permissionDecision": "deny"}}
    assert recorder._decision(json.dumps(deny)) == "block"
    assert recorder._decision(json.dumps({"decision": "block"})) == "block"
    assert recorder._decision(json.dumps({"continue": False})) == "block"
    ask = {"hookSpecificOutput": {"permissionDecision": "ask"}}
    assert recorder._decision(json.dumps(ask)) == "ask"
    defer = {"hookSpecificOutput": {"permissionDecision": "defer"}}
    assert recorder._decision(json.dumps(defer)) == "defer"
    context = {"hookSpecificOutput": {"additionalContext": "x"}}
    assert recorder._decision(json.dumps(context)) == "allow"
    assert recorder._decision("not json\n") == "allow"


def test_every_registered_hook_file_exists() -> None:
    """Given each hooks manifest, then every command it registers names a real file.

    ``blocking_hooks`` skips a registration whose file is gone, so without this
    a deleted hook left in ``hooks.json`` would read as a clean removal.
    """
    missing = []
    for manifest in sorted(recorder.ROOT.glob("plugins/*/hooks/hooks.json")):
        data = json.loads(manifest.read_text())
        for hook in recorder._registrations(
            data.get("hooks", data), manifest.parent.parent, recorder._HOOK_FILE
        ):
            if not hook.path.exists():
                missing.append(hook.key)
    assert not missing, missing
