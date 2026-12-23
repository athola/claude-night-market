"""Provide core tracking utilities for Minister.

Returns (JSON):
    success (bool): Whether operation completed successfully
    data.command (str): The command that was executed
    data.result (dict): Command-specific result data
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
import logging
import os
import sys
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from minister._vendored_leyline_atomic_file import write_atomic
from minister._vendored_leyline_sibling_plugins import sibling_plugin_dir


@dataclass
class Task:
    """Represent a task in the initiative."""

    id: str
    title: str
    initiative: str
    phase: str
    priority: str
    status: str
    owner: str
    effort_hours: float
    completion_percent: float
    due_date: str
    created_date: str
    updated_date: str
    github_issue: str | None = None


@dataclass
class InitiativeTracker:
    """Track progress across initiatives."""

    tasks: list[Task]
    last_updated: str


def _leyline_src(plugin_root: Path) -> Path | None:
    """Locate leyline's ``src`` beside this plugin, in either layout, or None.

    The layout search (checkout sibling, then the newest installed version
    in the plugin cache) is the vendored ``sibling_plugin_dir``, which
    needs no leyline on the path to run.
    """
    leyline = sibling_plugin_dir(plugin_root, "leyline")
    if leyline is None:
        return None
    src = leyline / "src"
    return src if src.is_dir() else None


def _load_shared_resolver(plugin_root: Path) -> Any | None:
    """Return leyline's ``plugin_data_dir``, putting it on the path first."""
    src = _leyline_src(plugin_root)
    if src is not None and str(src) not in sys.path:
        sys.path.insert(0, str(src))
    # Loaded dynamically rather than imported at module scope: the
    # sys.path entry established just above is what makes leyline
    # reachable, and at module scope it would not exist yet.
    try:
        module = importlib.import_module("leyline.plugin_data")
    except ImportError:  # pragma: no cover - leyline genuinely absent
        return None
    return module.plugin_data_dir


def _default_data_file() -> Path:
    """Return the tracking store's default location.

    Tracking data accumulates across releases, so it cannot live under
    the version that happened to write it. In an install the plugin root
    is ``~/.claude/plugins/cache/<marketplace>/minister/<version>/``, and
    a default derived from ``__file__`` alone would be abandoned by the
    next update. That is the defect issue #661 measured in memory-palace, where
    1,470 staged entries were stranded across a single upgrade.

    leyline holds the resolution rule so plugins cannot drift apart on
    it. The import is guarded because leyline's ``src`` is not on
    sys.path when this runs from an install tree, which is precisely the
    case that matters; the fallback keeps the version-scoped behavior
    rather than inventing a third answer, and is only reached on a host
    that both lacks leyline and predates ``CLAUDE_PLUGIN_DATA``.
    """
    plugin_root = Path(__file__).resolve().parents[2]
    resolver = _load_shared_resolver(plugin_root)
    if resolver is None:
        # Reached only on a host that has neither leyline nor the
        # variable, i.e. Claude Code before 2.1.78 with leyline
        # uninstalled. Keeping the old location beats guessing a new one.
        root = Path(os.environ.get("CLAUDE_PLUGIN_DATA") or plugin_root)
    else:
        root = resolver(plugin_root)
    return root / "data" / "project-data.json"


class ProjectTracker:
    """Manage the project tracking system."""

    DEFAULT_INITIATIVES = [
        "GitHub Projects Hygiene",
        "Pull Request Readiness",
        "Docs & Enablement",
    ]

    def __init__(
        self, data_file: Path | None = None, initiatives: list[str] | None = None
    ) -> None:
        """Initialize the project tracker."""
        self.data_file = data_file or _default_data_file()
        self.initiatives = initiatives or self.DEFAULT_INITIATIVES
        self.data = self._load_data()

    def _load_data(self) -> InitiativeTracker:
        """Load tracking data from file."""
        if self.data_file.exists():
            try:
                with open(self.data_file, encoding="utf-8") as file:
                    data = json.load(file)
            except (json.JSONDecodeError, OSError) as exc:
                # The next _save_data truncates data_file. Move the bytes
                # aside first so a half-written file is recoverable rather
                # than replaced by whatever the next add_task holds.
                stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                aside = self.data_file.with_name(
                    f"{self.data_file.stem}.corrupt-{stamp}{self.data_file.suffix}"
                )
                logger = logging.getLogger(__name__)
                try:
                    os.replace(self.data_file, aside)
                except OSError:
                    logger.warning(
                        "minister: corrupt data file %s (%s); could not be "
                        "moved aside, left in place",
                        self.data_file,
                        exc,
                    )
                else:
                    logger.warning(
                        "minister: corrupt data file %s (%s); moved aside to %s",
                        self.data_file,
                        exc,
                        aside,
                    )
                return InitiativeTracker([], datetime.now(timezone.utc).isoformat())
            tasks = [Task(**task) for task in data.get("tasks", [])]
            return InitiativeTracker(
                tasks, data.get("last_updated", datetime.now(timezone.utc).isoformat())
            )

        return InitiativeTracker([], datetime.now(timezone.utc).isoformat())

    def _save_data(self) -> None:
        """Save tracking data to file."""
        self.data_file.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "tasks": [asdict(task) for task in self.data.tasks],
            "last_updated": datetime.now(timezone.utc).isoformat(),
        }
        # mode=None: the tracker keeps the permissions a plain write gave it.
        write_atomic(self.data_file, json.dumps(data, indent=2), mode=None)

    def add_task(self, task: Task) -> None:
        """Add a new task to the tracker.

        Raises:
            ValueError: a task with this id already exists. ``update_task``
                stops at the first match, so a second task with the same
                id could never be updated.

        """
        if any(existing.id == task.id for existing in self.data.tasks):
            raise ValueError(f"Task id already exists: {task.id}")
        self.data.tasks.append(task)
        self._save_data()

    def update_task(self, task_id: str, updates: dict[str, Any]) -> None:
        """Update an existing task.

        Raises:
            KeyError: no task has ``task_id``.
            ValueError: ``updates`` names a field Task does not have.

        """
        unknown = set(updates) - {f.name for f in fields(Task)}
        if unknown:
            raise ValueError(f"Unknown task fields: {sorted(unknown)}")
        for task in self.data.tasks:
            if task.id == task_id:
                for key, value in updates.items():
                    setattr(task, key, value)
                task.updated_date = datetime.now(timezone.utc).isoformat()
                self._save_data()
                return
        raise KeyError(task_id)

    def get_tasks_by_initiative(self, initiative: str) -> list[Task]:
        """Get all tasks for a specific initiative."""
        return [task for task in self.data.tasks if task.initiative == initiative]

    def get_status_report(self) -> dict[str, Any]:
        """Generate detailed status report."""
        report: dict[str, Any] = {
            "last_updated": self.data.last_updated,
            "initiatives": {},
            "overall_metrics": self._calculate_overall_metrics(),
        }

        initiative_names = sorted(
            {task.initiative for task in self.data.tasks} | set(self.initiatives),
        )
        for initiative in initiative_names:
            tasks = self.get_tasks_by_initiative(initiative)
            report["initiatives"][initiative] = self._calculate_initiative_metrics(
                tasks
            )

        return report

    def _calculate_initiative_metrics(self, tasks: list[Task]) -> dict[str, Any]:
        """Calculate metrics for an initiative."""
        if not tasks:
            return {
                "total_tasks": 0,
                "completed_tasks": 0,
                "in_progress_tasks": 0,
                "total_effort": 0,
                "completed_effort": 0,
                "completion_percentage": 0,
                "average_task_completion": 0,
            }

        total_tasks = len(tasks)
        completed_tasks = len([task for task in tasks if task.status == "Done"])
        in_progress_tasks = len(
            [task for task in tasks if task.status == "In Progress"]
        )

        total_effort = sum(task.effort_hours for task in tasks)
        completed_effort = sum(
            task.effort_hours for task in tasks if task.status == "Done"
        )

        completion_percentage = (completed_tasks / total_tasks) * 100
        average_task_completion = (
            sum(task.completion_percent for task in tasks) / total_tasks
        )

        return {
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "in_progress_tasks": in_progress_tasks,
            "total_effort": total_effort,
            "completed_effort": completed_effort,
            "completion_percentage": round(completion_percentage, 1),
            "average_task_completion": round(average_task_completion, 1),
        }

    def _calculate_overall_metrics(self) -> dict[str, Any]:
        """Calculate overall project metrics."""
        all_tasks = self.data.tasks
        if not all_tasks:
            return {
                "total_tasks": 0,
                "overall_completion": 0,
                "total_effort": 0,
                "burn_rate": 0,
            }

        total_effort = 0.0
        completed_effort = 0.0
        completed_count = 0
        earliest: str | None = None
        for task in all_tasks:
            total_effort += task.effort_hours
            if earliest is None or task.created_date < earliest:
                earliest = task.created_date
            if task.status == "Done":
                completed_count += 1
                completed_effort += task.effort_hours

        total_tasks = len(all_tasks)
        overall_completion = (completed_count / total_tasks) * 100

        if earliest is None or earliest == "":
            weeks_elapsed = 1.0
        else:
            start_date = datetime.fromisoformat(earliest)
            if start_date.tzinfo is None:
                start_date = start_date.replace(tzinfo=timezone.utc)
            weeks_elapsed = max(1, (datetime.now(timezone.utc) - start_date).days / 7)
        burn_rate = completed_effort / weeks_elapsed

        return {
            "total_tasks": total_tasks,
            "overall_completion": round(overall_completion, 1),
            "total_effort": total_effort,
            "burn_rate": round(burn_rate, 1),
        }

    def format_github_comment(self, report: dict[str, Any] | None = None) -> str:
        """Render a markdown summary for GitHub issues and pull requests."""
        report = report or self.get_status_report()
        lines = [
            "### Initiative Pulse",
            f"Last updated: {report['last_updated']}",
            "",
            "| Initiative | Done | In Progress | Completion | Avg Task % |",
            "|------------|------|-------------|------------|-------------|",
        ]

        for initiative, metrics in report["initiatives"].items():
            # A `|` in the name would split the row into extra cells.
            name = initiative.replace("|", "\\|")
            lines.append(
                f"| {name} | "
                f"{metrics['completed_tasks']}/{metrics['total_tasks']} | "
                f"{metrics['in_progress_tasks']} | "
                f"{metrics['completion_percentage']}% | "
                f"{metrics['average_task_completion']}% |",
            )

        overall = report["overall_metrics"]
        lines.extend(
            [
                "",
                "### Overall Metrics",
                f"- Total tasks: {overall['total_tasks']}",
                f"- Completion: {overall['overall_completion']}%",
                f"- Total effort: {overall['total_effort']}h",
                f"- Burn rate: {overall['burn_rate']}h/week",
            ],
        )
        return "\n".join(lines)

    def export_csv(self, output_file: Path) -> None:
        """Export tasks to CSV file."""
        with open(output_file, "w", newline="", encoding="utf-8") as csvfile:
            fieldnames = [
                "id",
                "title",
                "initiative",
                "phase",
                "priority",
                "status",
                "owner",
                "effort_hours",
                "completion_percent",
                "due_date",
                "github_issue",
            ]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            writer.writeheader()
            for task in self.data.tasks:
                writer.writerow(
                    {
                        "id": task.id,
                        "title": task.title,
                        "initiative": task.initiative,
                        "phase": task.phase,
                        "priority": task.priority,
                        "status": task.status,
                        "owner": task.owner,
                        "effort_hours": task.effort_hours,
                        "completion_percent": task.completion_percent,
                        "due_date": task.due_date,
                        "github_issue": task.github_issue or "",
                    },
                )


def _add_task_subparser(subparsers: Any) -> None:
    """Register the ``add`` command and its required task fields."""
    add_parser = subparsers.add_parser("add", help="Add a new task")
    add_parser.add_argument("--id", required=True, help="Task ID")
    add_parser.add_argument("--title", required=True, help="Task title")
    add_parser.add_argument(
        "--initiative", required=True, help="Name of the initiative"
    )
    add_parser.add_argument(
        "--phase",
        required=True,
        choices=["Phase 1", "Phase 2", "Phase 3", "Planning/Ongoing"],
    )
    add_parser.add_argument(
        "--priority",
        required=True,
        choices=["High", "Medium", "Low"],
    )
    add_parser.add_argument("--owner", required=True, help="Task owner")
    add_parser.add_argument(
        "--effort",
        type=float,
        required=True,
        help="Effort in hours",
    )
    add_parser.add_argument("--due", required=True, help="Due date (YYYY-MM-DD)")
    add_parser.add_argument("--github-issue", help="GitHub issue or PR URL/number")


def build_cli_parser() -> argparse.ArgumentParser:
    """Create the CLI parser shared by scripts and tests."""
    parser = argparse.ArgumentParser(
        description="GitHub-centric initiative tracker for Claude Night Market",
    )
    parser.add_argument(
        "--output-json",
        action="store_true",
        help="Output results as JSON for programmatic use",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    _add_task_subparser(subparsers)

    update_parser = subparsers.add_parser("update", help="Update a task")
    update_parser.add_argument("--id", required=True, help="Task ID")
    update_parser.add_argument(
        "--status", choices=["To Do", "In Progress", "Review", "Done"]
    )
    update_parser.add_argument(
        "--completion", type=float, help="Completion percentage (0-100)"
    )
    update_parser.add_argument("--github-issue", help="GitHub issue or PR URL/number")

    status_parser = subparsers.add_parser("status", help="Show status report")
    status_parser.add_argument(
        "--github-comment",
        action="store_true",
        help="Output markdown summary for GitHub issues/PRs",
    )

    export_parser = subparsers.add_parser("export", help="Export tasks to CSV")
    export_parser.add_argument("--output", required=True, help="Output CSV file path")

    return parser


def _collect_updates(args: argparse.Namespace) -> dict[str, Any]:
    """Build the updates dict from CLI args for the update command."""
    updates: dict[str, Any] = {}
    if args.status:
        updates["status"] = args.status
    if args.completion is not None:
        updates["completion_percent"] = args.completion
    if args.github_issue is not None:
        updates["github_issue"] = args.github_issue
    return updates


def run_cli(argv: list[str] | None = None) -> int:
    """Execute the CLI entry point."""
    parser = build_cli_parser()
    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 0

    try:
        tracker = ProjectTracker()
        _CLI_COMMANDS[args.command](tracker, args)
        return 0

    except Exception as e:
        _output_error(f"Error executing command: {e}", args)
        return 1


def _cli_add(tracker: ProjectTracker, args: argparse.Namespace) -> None:
    """Add a new To Do task from the ``add`` arguments and report it."""
    task = Task(
        id=args.id,
        title=args.title,
        initiative=args.initiative,
        phase=args.phase,
        priority=args.priority,
        status="To Do",
        owner=args.owner,
        effort_hours=args.effort,
        completion_percent=0,
        due_date=args.due,
        created_date=datetime.now(timezone.utc).isoformat(),
        updated_date=datetime.now(timezone.utc).isoformat(),
        github_issue=args.github_issue,
    )
    tracker.add_task(task)
    add_result: dict[str, Any] = {
        "command": "add",
        "task_id": task.id,
        "title": task.title,
        "initiative": task.initiative,
    }
    _output_result(add_result, args)


def _cli_update(tracker: ProjectTracker, args: argparse.Namespace) -> None:
    """Apply the given field updates to a task, or report that none were given."""
    updates = _collect_updates(args)
    if updates:
        tracker.update_task(args.id, updates)
        _output_result(
            {"command": "update", "task_id": args.id, "updates": updates},
            args,
        )
    else:
        _output_result(
            {
                "command": "update",
                "task_id": args.id,
                "message": "No updates specified",
            },
            args,
        )


def _cli_status(tracker: ProjectTracker, args: argparse.Namespace) -> None:
    """Print the status report, as a GitHub comment when asked."""
    report = tracker.get_status_report()
    if hasattr(args, "github_comment") and args.github_comment:
        print(tracker.format_github_comment(report))
    else:
        _output_result({"command": "status", "report": report}, args)


def _cli_export(tracker: ProjectTracker, args: argparse.Namespace) -> None:
    """Write every task to the CSV file named by ``--output`` and report it."""
    output_path = Path(args.output)
    tracker.export_csv(output_path)
    export_result: dict[str, Any] = {
        "command": "export",
        "output_file": str(output_path),
        "tasks_exported": len(tracker.data.tasks),
    }
    _output_result(export_result, args)


#: The handler for each subcommand ``build_cli_parser`` defines.
_CLI_COMMANDS: dict[str, Callable[[ProjectTracker, argparse.Namespace], None]] = {
    "add": _cli_add,
    "update": _cli_update,
    "status": _cli_status,
    "export": _cli_export,
}


def _output_result(result: dict[str, Any], args: argparse.Namespace) -> None:
    """Print the result in the specified format."""
    if args.output_json:
        print(
            json.dumps(
                {
                    "success": True,
                    "data": result,
                },
                indent=2,
                default=str,
            )
        )
    else:
        # Human-readable format
        print(f"Command '{result['command']}' completed successfully")
        for key, value in result.items():
            if key != "command":
                print(f"  {key}: {value}")


def _output_error(message: str, args: argparse.Namespace) -> None:
    """Output error in requested format."""
    if args.output_json:
        print(
            json.dumps(
                {
                    "success": False,
                    "error": message,
                },
                indent=2,
            )
        )
    else:
        print(f"Error: {message}", file=sys.stderr)
