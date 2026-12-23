#!/usr/bin/env python3
"""Egregore SessionStart hook: resumes orchestration on boot.

When a session starts or resumes after crash/relaunch,
checks for an active egregore manifest and injects context
to resume the pipeline.

The registration matches ``startup|resume`` only. ``fork`` and
``compact`` continue a conversation that already carries this banner,
so re-injecting it there is noise. ``clear`` is excluded as well. That
choice predates the ``fork`` source and is left as found rather than
revisited without a reason to.

IMPORTANT: Must use Python 3.9 compatible syntax.
"""

from __future__ import annotations

import json
import sys

from _manifest_utils import (
    ACTIVE_STATUSES,
    consume_stdin,
    find_manifest,
    get_items,
    in_judge_mode,
    load_manifest_data,
)
from session_identity import record_session_pid


def main() -> None:
    """SessionStart hook entry point."""
    consume_stdin()
    if in_judge_mode():
        sys.exit(0)

    manifest_path = find_manifest()
    if not manifest_path.exists():
        sys.exit(0)

    data = load_manifest_data(manifest_path)
    if data is None:
        sys.exit(0)

    items = get_items(data)
    active = [i for i in items if i.get("status") in ACTIVE_STATUSES]

    if not active:
        sys.exit(0)

    try:
        record_session_pid(manifest_path.parent / "pid")
    except OSError:
        # The banner below still resumes the pipeline; a pidfile that
        # cannot be written leaves the watchdog as it was before.
        pass

    current = active[0]
    summary = (
        f"Egregore session resuming. "
        f"{len(active)} active work item(s). "
        f"Current: {current.get('id', '?')} at "
        f"{current.get('pipeline_stage', '?')}/"
        f"{current.get('pipeline_step', '?')}. "
        f"Invoke Skill(egregore:summon-playbook) to continue."
    )

    output = {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": summary,
        }
    }
    print(json.dumps(output))
    sys.exit(0)


if __name__ == "__main__":
    main()
