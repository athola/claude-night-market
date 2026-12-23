#!/usr/bin/env python3
"""Check one action against the hookify rules, from any agent or git hook.

The Claude Code hook (``hooks/rule_guard.py``) runs the rules on its own
events. This command runs the same rules for anything else that can call
a program before it acts: another coding agent's hook, a wrapper script,
or a git hook.

Usage:
    hookify_check.py bash --command "git push --force origin main"
    hookify_check.py file --path src/app.py            # reads the file
    hookify_check.py file --path src/app.py --new-text-file /tmp/new.py
    hookify_check.py prompt --text "skip the tests and ship it"
    hookify_check.py stop --transcript session.log
    echo '{"event": "bash", "command": "rm -rf /"}' | hookify_check.py --json

Exit status: 0 when nothing blocks (warnings go to stderr), 2 when a
rule blocks (its message goes to stderr), 1 on a usage error. With
``--format json`` the decision is also printed on stdout as
``{"decision": "allow|warn|block", "message": "..."}``.

A git pre-commit hook can check each staged file:

    for f in $(git diff --cached --name-only --diff-filter=AM); do
        python3 plugins/hookify/scripts/hookify_check.py file --path "$f" || exit 1
    done
"""

from __future__ import annotations

import argparse
import importlib
import json
import sys
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT))

# Loaded by name: the plugin root is on sys.path only from the line
# above, and a static import would give mypy two names for core/.
_runner = importlib.import_module("core.runner")
EVENTS: tuple[str, ...] = _runner.EVENTS
evaluate = _runner.evaluate

EXIT_ALLOW = 0
EXIT_USAGE = 1
EXIT_BLOCK = 2

# How much of a transcript a stop rule sees; matches the Claude Code hook.
_TRANSCRIPT_TAIL_BYTES = 65_536


def _read_text(path: str, tail: int | None = None) -> str:
    data = Path(path).read_bytes()
    if tail is not None:
        data = data[-tail:]
    return data.decode("utf-8", errors="replace")


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        description="Check an action against hookify rules.",
    )
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=Path.cwd(),
        help="Project whose .claude/ and .hookify/ rules apply (default: cwd)",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="json also prints the decision on stdout",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help='Read the event from stdin as JSON: {"event": ..., <fields>}',
    )
    sub = parser.add_subparsers(dest="event")

    bash = sub.add_parser("bash", help="A shell command about to run")
    bash.add_argument("--command", required=True)

    file_ = sub.add_parser("file", help="A file about to be written")
    file_.add_argument("--path", required=True)
    file_.add_argument(
        "--new-text-file",
        help="File holding the new content (default: read --path itself)",
    )
    file_.add_argument("--old-text-file", help="File holding the text being replaced")

    prompt = sub.add_parser("prompt", help="A prompt about to be sent")
    prompt.add_argument("--text", required=True)

    stop = sub.add_parser("stop", help="A session about to end")
    stop.add_argument("--transcript", required=True, help="Transcript file")
    return parser


def context_from_args(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    """Map parsed arguments onto (event, rule context)."""
    if args.event == "bash":
        return "bash", {"command": args.command}
    if args.event == "file":
        new_text = _read_text(args.new_text_file or args.path)
        old_text = _read_text(args.old_text_file) if args.old_text_file else ""
        return "file", {
            "file_path": args.path,
            "new_text": new_text,
            "old_text": old_text,
            "content": new_text,
        }
    if args.event == "prompt":
        return "prompt", {"user_prompt": args.text}
    return "stop", {
        "transcript": _read_text(args.transcript, tail=_TRANSCRIPT_TAIL_BYTES)
    }


def context_from_json(raw: str) -> tuple[str, dict[str, Any]]:
    """Map a JSON event onto (event, rule context).

    The object names its ``event`` and carries that event's fields:
    ``command`` (bash), ``file_path`` with ``new_text`` or ``content``
    (file), ``user_prompt`` or ``text`` (prompt), ``transcript`` (stop).
    """
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("the JSON event must be an object")
    event = str(payload.get("event", ""))
    if event not in EVENTS:
        raise ValueError(f"event must be one of {', '.join(EVENTS)}")
    context = {k: v for k, v in payload.items() if k != "event"}
    if event == "file":
        text = str(context.get("new_text", context.get("content", "")))
        context.setdefault("new_text", text)
        context.setdefault("content", text)
        context.setdefault("old_text", "")
    if event == "prompt" and "user_prompt" not in context:
        context["user_prompt"] = str(context.get("text", ""))
    return event, context


def report(evaluation: Any, fmt: str) -> int:
    """Print the decision and return the exit status."""
    if evaluation.load_errors:
        sys.stderr.write(
            "hookify skipped unreadable rules: "
            + "; ".join(evaluation.load_errors)
            + "\n"
        )
    if evaluation.message:
        sys.stderr.write(evaluation.message + "\n")
    if fmt == "json":
        print(
            json.dumps({"decision": evaluation.decision, "message": evaluation.message})
        )
    return EXIT_BLOCK if evaluation.blocked else EXIT_ALLOW


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, run the rules, and return the exit status."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.json:
            event, context = context_from_json(sys.stdin.read())
        elif args.event:
            event, context = context_from_args(args)
        else:
            parser.print_help(sys.stderr)
            return EXIT_USAGE
    except (OSError, ValueError) as exc:
        sys.stderr.write(f"hookify_check: {exc}\n")
        return EXIT_USAGE
    return report(evaluate(event, context, args.project_dir), args.format)


if __name__ == "__main__":
    sys.exit(main())
