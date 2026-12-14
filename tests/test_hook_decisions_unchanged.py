"""A cut may change what hooks say. It may not change what they block.

``tests/hook_decisions/baseline.json`` was recorded before any code was
removed. Each test here replays the same payloads at HEAD:

- a hook that still exists decides every payload exactly as it did;
- a hook that no longer exists blocked nothing, in either variant, when
  the baseline was taken;
- the payload set is strong enough to make known guards block, so an
  all-allow baseline cannot pass these tests vacuously.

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
    """Given a hook gone from HEAD, then the baseline shows it never blocked or asked."""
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
    ],
)
def test_payloads_make_known_guards_block(hook: str, variant: str) -> None:
    """Given a guard with a known trigger, then the baseline records at least one block."""
    keys = [k for k in BASELINE if k.endswith("|" + hook)]
    assert keys, f"{hook} missing from the baseline"
    assert any(recorder.blocks_anything(BASELINE[k], variant) for k in keys)


def test_decision_parser_reads_each_block_shape() -> None:
    """Given each documented block output, then it reduces to block; anything else to allow."""
    deny = {"hookSpecificOutput": {"permissionDecision": "deny"}}
    assert recorder._decision(json.dumps(deny)) == "block"
    assert recorder._decision(json.dumps({"decision": "block"})) == "block"
    assert recorder._decision(json.dumps({"continue": False})) == "block"
    ask = {"hookSpecificOutput": {"permissionDecision": "ask"}}
    assert recorder._decision(json.dumps(ask)) == "ask"
    context = {"hookSpecificOutput": {"additionalContext": "x"}}
    assert recorder._decision(json.dumps(context)) == "allow"
    assert recorder._decision("not json\n") == "allow"
