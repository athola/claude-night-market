"""The research playbook states what to do when a plan outgrows the host.

On 2026-12-04 a five-channel plan met night-market's rule asking for plan
mode at four agents. The playbook said only "dispatch every channel", so
the session improvised: it dropped TRIZ and ran the web channel inline
with no control. Each assertion anchors on a clause unique to the
passage it guards.
"""

from __future__ import annotations

from pathlib import Path

PLAYBOOK = (
    Path(__file__).resolve().parents[2] / "skills" / "research-playbook" / "SKILL.md"
)


def test_a_capped_dispatch_names_the_three_choices() -> None:
    text = " ".join(PLAYBOOK.read_text().split())
    assert "When the plan exceeds the cap, ask the user to choose" in text
    assert "run the `tome:research` workflow" in text
    assert "approve the roster in plan mode" in text


def test_an_inline_channel_is_ruled_out_with_its_reason() -> None:
    text = " ".join(PLAYBOOK.read_text().split())
    assert "Do not run a channel inline in place of its agent" in text
    assert "an inline search records no control" in text


def test_an_ignored_report_path_is_checked() -> None:
    text = " ".join(PLAYBOOK.read_text().split())
    assert "Check the path with `git check-ignore`" in text
    assert "`/tome:export`" in text
