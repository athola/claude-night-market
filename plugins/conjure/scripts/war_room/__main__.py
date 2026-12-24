"""Command-line entry point for the War Room expert panel.

Run from the conjure plugin root::

    python3 -m scripts.war_room --help

The attune war-room playbook is followed by a session, and that session
answers the native seats (Supreme Commander, Chief Strategist) itself.
What it cannot do by hand is reach the external seats with the right
argv, environment and refusal checks, or tally ballots the same way
every time. This module exposes those parts:

- ``panel``: which seats a mode convenes and whether each can answer,
  without a model call
- ``consult``: send one prompt to external seats in parallel and print
  their answers, failures and unavailable seats as JSON
- ``tally``: Borda-count a set of ballots against COA labels
- ``suggest``: the keyword check for whether a message warrants a panel
- ``assess``: the Reversibility Score of five dimension scores, and the
  deliberation mode it routes to

An unavailable seat is reported, not filled. The playbook says a panel
that could not reach external models is not a panel, so the fallback
model the orchestrator uses runs only under ``--allow-haiku-fallback``
and every answer it produces is labeled with the model that gave it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from scripts.war_room import experts as _experts
from scripts.war_room.experts import (
    EXPERT_CONFIGS,
    FULL_COUNCIL,
    LIGHTWEIGHT_PANEL,
    active_panel,
    clear_availability_cache,
    get_fallback_notice,
    unavailable_reason,
)
from scripts.war_room.hooks import should_suggest_war_room
from scripts.war_room.models import WarRoomSession
from scripts.war_room.orchestrator import WarRoomOrchestrator
from scripts.war_room.phases import compute_borda_scores
from scripts.war_room.reversibility import DIMENSIONS, PROFILES, assess

_PANELS = {"lightweight": LIGHTWEIGHT_PANEL, "full_council": FULL_COUNCIL}

# Exit codes: 0 every requested seat answered, 1 at least one did not,
# 2 the request itself was wrong (unknown or native seat, bad input).
_EXIT_PARTIAL = 1
_EXIT_USAGE = 2


def _seat_row(key: str, available: bool | None) -> dict[str, Any]:
    expert = EXPERT_CONFIGS[key]
    row: dict[str, Any] = {
        "seat": key,
        "role": expert.role,
        "service": expert.service,
        "model": expert.model,
        "phases": list(expert.phases),
        "native": expert.service == "native",
    }
    if available is not None:
        row["available"] = available
        reason = unavailable_reason(expert)
        if not available and reason:
            row["reason"] = reason
    return row


async def _panel(mode: str) -> list[dict[str, Any]]:
    clear_availability_cache()
    rows = []
    for key in active_panel(_PANELS[mode]):
        expert = EXPERT_CONFIGS[key]
        if expert.service == "native":
            rows.append(_seat_row(key, None))
            continue
        available = await _experts.check_expert_availability(expert)
        rows.append(_seat_row(key, available))
    return rows


def _read_text(source: str) -> str:
    if source == "-":
        return sys.stdin.read()
    return Path(source).read_text()


async def _consult(
    seats: list[str], prompt: str, phase: str, allow_fallback: bool
) -> dict[str, Any]:
    clear_availability_cache()
    unavailable: dict[str, str] = {}
    callable_seats: list[str] = []
    for key in seats:
        expert = EXPERT_CONFIGS[key]
        if await _experts.check_expert_availability(expert) or allow_fallback:
            callable_seats.append(key)
        else:
            unavailable[key] = unavailable_reason(expert) or "unavailable"

    session = WarRoomSession(session_id="war-room-consult", problem_statement="")
    answers: dict[str, str] = {}
    if callable_seats:
        # Construction writes nothing and _invoke_parallel never persists.
        orch = WarRoomOrchestrator()
        answers = await orch._invoke_parallel(
            callable_seats, {"default": prompt}, session, phase
        )

    models = {
        node.expert_role: node.expert_model
        for node in session.merkle_dag.nodes.values()
    }
    return {
        "answers": {
            key: {
                "role": EXPERT_CONFIGS[key].role,
                "model": models.get(
                    EXPERT_CONFIGS[key].role, EXPERT_CONFIGS[key].model
                ),
                "text": text,
            }
            for key, text in answers.items()
        },
        "failures": session.artifacts.get("expert_failures", {}),
        "unavailable": unavailable,
        "fallback_notice": get_fallback_notice().strip(),
    }


def _cmd_panel(args: argparse.Namespace) -> int:
    print(json.dumps(asyncio.run(_panel(args.mode)), indent=2))
    return 0


def _cmd_consult(args: argparse.Namespace) -> int:
    for key in args.seat:
        if key not in EXPERT_CONFIGS:
            print(f"unknown seat: {key}", file=sys.stderr)
            return _EXIT_USAGE
        if EXPERT_CONFIGS[key].service == "native":
            print(
                f"{key} is a native seat: the session answers it, not this script",
                file=sys.stderr,
            )
            return _EXIT_USAGE
    # A repeated seat would be asked once and then counted as missing.
    seats = list(dict.fromkeys(args.seat))
    try:
        prompt = _read_text(args.prompt_file)
    except (OSError, UnicodeDecodeError) as exc:
        print(f"cannot read prompt {args.prompt_file}: {exc}", file=sys.stderr)
        return _EXIT_USAGE
    if not prompt.strip():
        print("prompt is empty", file=sys.stderr)
        return _EXIT_USAGE
    result = asyncio.run(_consult(seats, prompt, args.phase, args.allow_haiku_fallback))
    print(json.dumps(result, indent=2))
    return 0 if len(result["answers"]) == len(seats) else _EXIT_PARTIAL


def _cmd_tally(args: argparse.Namespace) -> int:
    try:
        ballots = json.loads(_read_text(args.ballots))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"cannot read ballots {args.ballots}: {exc}", file=sys.stderr)
        return _EXIT_USAGE
    if not isinstance(ballots, dict) or not all(
        isinstance(v, str) for v in ballots.values()
    ):
        print("ballots must be a JSON object of voter to ballot text", file=sys.stderr)
        return _EXIT_USAGE
    scores = compute_borda_scores(ballots, args.labels)
    ranking = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    # Sorting breaks a tie by argument order, which is not a verdict.
    by_score: dict[int, list[str]] = {}
    for label, score in ranking:
        by_score.setdefault(score, []).append(label)
    ties = [labels for labels in by_score.values() if len(labels) > 1]
    print(
        json.dumps(
            {
                "scores": scores,
                "ranking": [label for label, _ in ranking],
                "ties": ties,
            },
            indent=2,
        )
    )
    return 0


def _cmd_suggest(args: argparse.Namespace) -> int:
    print(json.dumps(should_suggest_war_room(args.message, args.threshold), indent=2))
    return 0


def _cmd_assess(args: argparse.Namespace) -> int:
    scores = {name: getattr(args, name) for name in DIMENSIONS}
    print(json.dumps(assess(scores, args.thresholds), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser for ``python -m scripts.war_room``."""
    parser = argparse.ArgumentParser(
        prog="python -m scripts.war_room",
        description=(
            "War Room panel tools: list and check seats, consult external "
            "seats, tally Borda ballots. Output is JSON on stdout."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    panel = sub.add_parser("panel", help="list a mode's seats and availability")
    panel.add_argument("--mode", choices=sorted(_PANELS), default="lightweight")
    panel.set_defaults(func=_cmd_panel)

    consult = sub.add_parser(
        "consult", help="send one prompt to external seats in parallel"
    )
    consult.add_argument(
        "--seat",
        action="append",
        required=True,
        help="seat key from `panel`, repeatable (native seats are refused)",
    )
    consult.add_argument(
        "--prompt-file", required=True, help="file holding the prompt, or - for stdin"
    )
    consult.add_argument(
        "--phase", default="consult", help="phase name recorded with failures"
    )
    consult.add_argument(
        "--allow-haiku-fallback",
        action="store_true",
        # argparse expands "%" in help text.
        help=(
            f"answer unavailable seats with {_experts.fallback_model()}, "
            "labeled as such"
        ).replace("%", "%%"),
    )
    consult.set_defaults(func=_cmd_consult)

    tally = sub.add_parser("tally", help="Borda-count ballots")
    tally.add_argument(
        "--ballots", required=True, help="JSON file of voter to ballot text, or -"
    )
    tally.add_argument("labels", nargs="+", help="COA labels, e.g. COA_A COA_B")
    tally.set_defaults(func=_cmd_tally)

    suggest = sub.add_parser("suggest", help="does a message warrant a panel")
    suggest.add_argument("message")
    suggest.add_argument("--threshold", type=float, default=0.7)
    suggest.set_defaults(func=_cmd_suggest)

    assess_cmd = sub.add_parser(
        "assess", help="Reversibility Score and the mode it routes to"
    )
    for name in DIMENSIONS:
        assess_cmd.add_argument(
            f"--{name.replace('_', '-')}",
            dest=name,
            type=int,
            choices=range(1, 6),
            required=True,
            metavar="1-5",
        )
    assess_cmd.add_argument("--thresholds", choices=sorted(PROFILES), default="default")
    assess_cmd.set_defaults(func=_cmd_assess)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse ``argv`` and run the chosen subcommand."""
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
