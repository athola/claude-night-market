"""Calculate and report key metrics for a digital garden.

Process a JSON file representing a digital garden to derive concrete insights
into its health and maintenance. Quantify 'link density' to reflect
interconnectedness and 'recency of maintenance' to highlight areas that may
need attention. Output can be formatted for human readability, brief
summaries, or Prometheus ingestion, aiding continuous tending of a digital
knowledge base.

Expected JSON schema for garden files:

{
  "garden": {
    "plots": [
      {
        "name": "plot-name",
        "inbound_links": ["a", "b"],
        "outbound_links": ["c"],
        "last_tended": "2025-11-20T12:00:00"
      }
    ]
  }
}
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

SECONDS_PER_DAY = 86400


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Calculate link density and tending recency for a digital garden JSON file.",
    )
    parser.add_argument(
        "path",
        type=Path,
        help="Path to garden JSON file (see docstring schema).",
    )
    parser.add_argument(
        "--now",
        type=str,
        default=None,
        help="Override current timestamp (ISO 8601) for reproducible runs.",
    )
    parser.add_argument(
        "--format",
        choices=["json", "brief", "prometheus"],
        default="json",
        help="Output format (json, brief one-line, or prometheus).",
    )
    parser.add_argument(
        "--label",
        type=str,
        default=None,
        help="Optional label for Prometheus output (defaults to file stem).",
    )
    parser.add_argument(
        "--tending-queue",
        type=Path,
        default=None,
        help="Optional path to the vitality tending queue emitted by update_vitality_scores.",
    )
    return parser.parse_args()


def iso_to_datetime(value: str) -> datetime:
    """Convert an ISO 8601 string to a timezone-aware datetime object.

    A naive timestamp is read as UTC, as decay_model and index_analytics
    read it. ``astimezone`` would read it as host local time. A trailing
    ``Z`` is rewritten to ``+00:00``, since ``fromisoformat`` only accepts
    it from Python 3.11 and the plugin supports 3.9.
    """
    text = value.strip()
    if text[-1:] in ("Z", "z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def compute_metrics(data: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Compute metrics for the garden.

    Args:
        data: The garden data from the JSON file.
        now: The current timestamp.

    Returns:
        A dictionary of computed metrics.

    """
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    plots = data.get("garden", {}).get("plots", [])
    if not plots:
        return {"plots": 0, "link_density": 0.0, "avg_days_since_tend": None}

    link_counts = []
    days_since_tend = []

    for plot in plots:
        inbound = plot.get("inbound_links", []) or []
        outbound = plot.get("outbound_links", []) or []
        link_counts.append(len(set(inbound)) + len(set(outbound)))

        last_tended = plot.get("last_tended")
        if last_tended:
            dt = iso_to_datetime(last_tended)
            # A future stamp is clock skew, not negative staleness.
            days = max(0.0, (now - dt).total_seconds() / SECONDS_PER_DAY)
            days_since_tend.append(days)

    avg_links = mean(link_counts) if link_counts else 0.0
    avg_days = mean(days_since_tend) if days_since_tend else None

    return {
        "plots": len(plots),
        "link_density": round(avg_links, 2),
        "avg_days_since_tend": round(avg_days, 2) if avg_days is not None else None,
    }


def summarize_tending_queue(queue_path: Path) -> dict[str, Any]:
    """Summarize tending queue entries for telemetry.

    A queue that exists but cannot be read or parsed adds an ``error`` key,
    so it does not read as an empty queue.
    """
    if not queue_path.exists():
        return {"stale": 0, "probation_overdue": 0}
    try:
        queue_data = json.loads(queue_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return {"stale": 0, "probation_overdue": 0, "error": str(exc)}
    return {
        "stale": len(queue_data.get("stale", [])),
        "probation_overdue": len(queue_data.get("probation_overdue", [])),
    }


def compute_garden_metrics(
    path: Path,
    now: datetime | None = None,
    queue_path: Path | None = None,
) -> dict[str, Any]:
    """Load a digital garden file and compute its key metrics.

    Read the JSON garden file and calculate metrics such as link density
    and average days since last tending. Allow overriding the current timestamp
    for reproducible metric calculations.

    Args:
        path: Path to the digital garden's JSON file.
        now: Optional `datetime` object to use as the current time. If not
             provided, use the actual current timezone.utc time.
        queue_path: Optional path to tending queue data for queue-aware metrics.

    Returns:
        Dictionary containing the computed metrics.

    """
    current_time = now or datetime.now(timezone.utc)
    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    metrics = compute_metrics(data, current_time)
    if queue_path:
        metrics["tending_queue"] = summarize_tending_queue(queue_path)
    return metrics


def main() -> int:
    """Parse arguments, compute metrics, and print the output."""
    args = parse_args()
    now = iso_to_datetime(args.now) if args.now else datetime.now(timezone.utc)

    metrics = compute_garden_metrics(args.path, now, args.tending_queue)
    if args.format == "brief":
        avg_days = metrics.get("avg_days_since_tend")
        avg_str = f"{avg_days:.1f}" if avg_days is not None else "n/a"
        print(
            f"plots={metrics['plots']} "
            f"link_density={metrics['link_density']:.2f} "
            f"avg_days_since_tend={avg_str}"
        )
    elif args.format == "prometheus":
        label = args.label or args.path.stem
        print(f'garden_plots{{garden="{label}"}} {metrics["plots"]}')
        print(f'garden_link_density{{garden="{label}"}} {metrics["link_density"]}')
        avg_days = metrics.get("avg_days_since_tend")
        if avg_days is not None:
            print(f'garden_avg_days_since_tend{{garden="{label}"}} {avg_days}')
    else:
        print(json.dumps(metrics, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
