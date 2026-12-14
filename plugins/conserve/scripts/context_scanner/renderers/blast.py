"""Blast radius rendering."""

from __future__ import annotations

from ..models import BlastResult


def render_blast_radius(result: BlastResult) -> str:
    """Render blast radius result as markdown."""
    lines = [
        f"# Blast Radius: {result.target}",
        f"Direct dependents: {len(result.direct)}"
        f" | Transitive: {len(result.transitive)}",
        "",
    ]

    if result.direct:
        lines.append("## Direct (imported by)")
        for f in result.direct:
            lines.append(f"  {f}")
        lines.append("")

    if result.transitive:
        lines.append("## Transitive (2nd+ degree)")
        for f, via in result.transitive:
            lines.append(f"  {f} (via {via})")
        lines.append("")

    if result.total_affected == 0:
        lines.append("No dependents found.")

    return "\n".join(lines)
