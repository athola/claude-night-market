#!/usr/bin/env python3
"""Show where a Claude Code session's spend went, from its transcript.

Compressing tool output is usually aimed at the wrong number. A billed-run
study of Claude Code found token reduction and cost reduction correlated at
r = 0.15, because prompt-cache writes and reads dominate input cost (arXiv
2607.12161). This ledger reports the split, in base-input units so no price
list goes stale, and the re-read cost of each tool result: a result stays in
the cached prefix and is read again by every later request until a
compaction drops it.

A unit is one token at its own model's base input price. A session that
mixes models, such as Opus with Haiku or provider subagents, adds units of
different worth, so its totals and shares compare spend within one model
only.

Usage:
    session_cost.py TRANSCRIPT.jsonl [--top N] [--json]
    cusage --json | session_cost.py -
    session_cost.py CURSOR_AGENT_RESULTS.jsonl

Cursor transcripts record no usage, so for Cursor the ledger reads Cursor's
own usage data instead: ``cusage --json`` output (the dashboard usage API)
or the result lines of ``cursor-agent -p --output-format json``. Those carry
the cache split but no write duration, and Cursor's cost includes its Token
Rate, so that report gives token shares rather than price-weighted ones.

The newest transcript for a project is the newest file in
``~/.claude/projects/<project-slug>/``. Subagents write their own
transcripts under ``<session-id>/subagents/``. Run the ledger on each one to
include their spend.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any, NamedTuple

# Relative to base input, from platform.claude.com/docs/en/about-claude/pricing
# (2026-11-20). Writes and output are the same multiple on every Claude model.
WRITE_5M_RATE = 1.25
WRITE_1H_RATE = 2.0
OUTPUT_RATE = 5.0
# Cache reads are 0.1x on Claude models except these.
_CACHE_READ_RATES = (
    ("claude-fable-5-2", 0.025),
    ("claude-mythos-5-2", 0.025),
    ("claude-fable-5-1", 0.025),
    ("claude-mythos-5-1", 0.025),
    ("claude-opus-5-5", 0.05),
    ("claude-sonnet-5-5", 0.05),
)
DEFAULT_CACHE_READ_RATE = 0.1


class Rates(NamedTuple):
    """Price multiples of one model, relative to its own base input."""

    cache_read: float
    cache_write_5m: float
    cache_write_1h: float
    output: float


# Providers people reach by pointing Claude Code at an Anthropic-compatible
# endpoint, so their ids land in Claude Code transcripts. Each row is the
# vendor's list price divided by its base input price, read 2026-12-04. A
# provider that lists no cache-write price bills cache creation as input
# (1.0). Matching is by lowercase prefix; a longer prefix comes first.
_PROVIDER_RATES: tuple[tuple[str, Rates | None], ...] = (
    # docs.z.ai/guides/overview/pricing.md: 1.40 in, 0.26 cached, 4.40 out,
    # cache storage free. GLM-5.2, 5.3 and 5.4 share one price. glm-5.3-flash
    # lists 0.15 in and 0.50 out but no cached price, so it stays unpriced.
    ("glm-5.3-flash", None),
    ("glm-5.2", Rates(0.26 / 1.40, 1.0, 1.0, 4.40 / 1.40)),
    ("glm-5.3", Rates(0.26 / 1.40, 1.0, 1.0, 4.40 / 1.40)),
    ("glm-5.4", Rates(0.26 / 1.40, 1.0, 1.0, 4.40 / 1.40)),
    # platform.moonshot.ai/docs/pricing/chat: 2.00 in, 0.20 cached,
    # 2.00 5-minute write, 4.00 1-hour write, 10.00 out.
    ("kimi-k3.1-pro", Rates(0.1, 1.0, 2.0, 5.0)),
    # api-docs.deepseek.com/quick_start/pricing: off-peak halves every
    # price, so the multiples hold at both times.
    ("deepseek-v4-pro", Rates(0.044 / 1.32, 1.0, 1.0, 3.0)),
    ("deepseek-flash", Rates(0.006 / 0.30, 1.0, 1.0, 4.0)),
    # platform.minimax.io/docs/guides/pricing.md
    ("minimax-m3.1-flash", Rates(0.1, 1.0, 1.0, 4.0)),
    ("minimax-m4", Rates(0.05 / 0.80, 1.0, 1.0, 3.10 / 0.80)),
    ("minimax-m3", Rates(0.2, 1.0, 1.0, 4.0)),
)
CHARS_PER_TOKEN = 4
CATEGORIES = ("input", "cache_write_5m", "cache_write_1h", "cache_read", "output")
_LABELS = {
    "input": "uncached input",
    "cache_write_5m": "cache write 5m",
    "cache_write_1h": "cache write 1h",
    "cache_read": "cache read",
    "output": "output",
}


def model_rates(model: str) -> Rates | None:
    """Return *model*'s price multiples, or None when no list price is known."""
    for prefix, rate in _CACHE_READ_RATES:
        if model.startswith(prefix):
            return Rates(rate, WRITE_5M_RATE, WRITE_1H_RATE, OUTPUT_RATE)
    if model.startswith("claude-"):
        return Rates(DEFAULT_CACHE_READ_RATE, WRITE_5M_RATE, WRITE_1H_RATE, OUTPUT_RATE)
    lowered = model.lower()
    for prefix, rates in _PROVIDER_RATES:
        if lowered.startswith(prefix):
            return rates
    return None


def _request_rate(model: str, counts: dict[str, int]) -> float | None:
    rates = model_rates(model)
    if rates is not None:
        return rates.cache_read
    # A request that bills nothing needs no price, so an unknown model
    # there (Claude Code's <synthetic> messages) costs a known zero.
    return None if any(counts.values()) else 0.0


def _result_chars(content: object) -> int:
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        return sum(
            len(block.get("text") or "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return 0


def _usage_tokens(usage: dict[str, Any]) -> dict[str, int]:
    split = usage.get("cache_creation")
    if isinstance(split, dict):
        write_5m = split.get("ephemeral_5m_input_tokens") or 0
        write_1h = split.get("ephemeral_1h_input_tokens") or 0
    else:
        write_5m = usage.get("cache_creation_input_tokens") or 0
        write_1h = 0
    return {
        "input": usage.get("input_tokens") or 0,
        "cache_write_5m": write_5m,
        "cache_write_1h": write_1h,
        "cache_read": usage.get("cache_read_input_tokens") or 0,
        "output": usage.get("output_tokens") or 0,
    }


class _Ledger:
    """Accumulate usage per request and the re-reads of each tool result."""

    def __init__(self) -> None:
        self.usage_by_id: dict[str, tuple[str, dict[str, int]]] = {}
        self.tool_names: dict[str, str] = {}
        self.results: list[dict[str, Any]] = []
        self.resident: list[dict[str, Any]] = []
        # Each request's id, in order. A result is sent by every request
        # from the one after it arrives until a compaction. Rates are read
        # from usage_by_id at the end, because a repeated message keeps
        # its last counts and the rate depends on them.
        self.request_ids: list[str] = []
        # Cursor rows carry "role" and no "type", and no usage at all.
        self.cursor_rows = 0

    def assistant(self, message: dict[str, Any]) -> None:
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                self.tool_names[block.get("id", "")] = block.get("name", "?")
        msg_id = message.get("id")
        usage = message.get("usage")
        if not msg_id or not isinstance(usage, dict):
            return
        if msg_id not in self.usage_by_id:
            self.request_ids.append(msg_id)
        self.usage_by_id[msg_id] = (message.get("model") or "", _usage_tokens(usage))

    def user(self, message: dict[str, Any]) -> None:
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                row = {
                    "tool": self.tool_names.get(block.get("tool_use_id", ""), "?"),
                    "tokens": _result_chars(block.get("content")) // CHARS_PER_TOKEN,
                    "first_request": len(self.request_ids),
                    "end_request": None,
                    "rereads": 0,
                    "reread_units": 0.0,
                }
                self.results.append(row)
                self.resident.append(row)

    def compacted(self) -> None:
        for row in self.resident:
            row["end_request"] = len(self.request_ids)
        self.resident = []

    def _count_rereads(self) -> None:
        # The first send writes a result to the cache and each later send
        # reads it back, at the rate of the request that sends it.
        # A re-read by an unpriced request leaves the row's cost unknown.
        cumulative = [0.0]
        unpriced = [0]
        for msg_id in self.request_ids:
            rate = _request_rate(*self.usage_by_id[msg_id])
            cumulative.append(cumulative[-1] + (rate or 0.0))
            unpriced.append(unpriced[-1] + (rate is None))
        for row in self.results:
            end = row["end_request"]
            if end is None:
                end = len(self.request_ids)
            first_reread = min(row["first_request"] + 1, end)
            row["rereads"] = end - first_reread
            if unpriced[end] > unpriced[first_reread]:
                row["reread_units"] = None
            else:
                row["reread_units"] = row["tokens"] * (
                    cumulative[end] - cumulative[first_reread]
                )

    def report(self, top: int, skipped: int) -> dict[str, Any]:
        tokens = dict.fromkeys(CATEGORIES, 0)
        units = dict.fromkeys(CATEGORIES, 0.0)
        unpriced_models: set[str] = set()
        unpriced_tokens = 0
        for model, counts in self.usage_by_id.values():
            for key in CATEGORIES:
                tokens[key] += counts[key]
            rates = model_rates(model)
            if rates is None:
                if any(counts.values()):
                    unpriced_models.add(model or "?")
                    unpriced_tokens += sum(counts.values())
                continue
            units["input"] += counts["input"]
            units["cache_write_5m"] += counts["cache_write_5m"] * rates.cache_write_5m
            units["cache_write_1h"] += counts["cache_write_1h"] * rates.cache_write_1h
            units["cache_read"] += counts["cache_read"] * rates.cache_read
            units["output"] += counts["output"] * rates.output
        total = sum(units.values())
        self._count_rereads()
        ranked = sorted(
            self.results,
            key=lambda row: (row["reread_units"] is not None, row["reread_units"] or 0),
            reverse=True,
        )
        unknown_rereads = sum(row["reread_units"] is None for row in self.results)
        cursor = self.cursor_rows > 0 and not self.usage_by_id
        return {
            "format": "cursor" if cursor else "claude",
            "requests": len(self.usage_by_id),
            "skipped_lines": skipped,
            "tokens": tokens,
            "units": units,
            "shares": {key: units[key] / total for key in CATEGORIES} if total else {},
            "unpriced_models": sorted(unpriced_models),
            "unpriced_tokens": unpriced_tokens,
            "tool_results": {
                "count": len(self.results),
                "tokens": sum(row["tokens"] for row in self.results),
                "reread_units": None
                if unknown_rereads
                else sum(row["reread_units"] for row in self.results),
                "reread_unknown": unknown_rereads,
            },
            "top_tool_results": [
                {key: row[key] for key in ("tool", "tokens", "rereads", "reread_units")}
                for row in ranked[:top]
            ],
        }


def summarize(lines: Iterable[str], top: int = 5) -> dict[str, Any]:
    """Build the spend report from transcript lines."""
    ledger = _Ledger()
    skipped = 0
    for line in lines:
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            entry = None
        if not isinstance(entry, dict):
            skipped += 1
            continue
        kind = entry.get("type")
        message = entry.get("message")
        if kind is None and "role" in entry:
            ledger.cursor_rows += 1
        if kind == "system" and entry.get("subtype") == "compact_boundary":
            ledger.compacted()
        elif kind == "assistant" and isinstance(message, dict):
            ledger.assistant(message)
        elif kind == "user" and isinstance(message, dict):
            ledger.user(message)
    return ledger.report(top, skipped)


CURSOR_CATEGORIES = ("input", "cache_write", "cache_read", "output")
_CURSOR_SOURCES = (
    "`cursor-agent -p --output-format json` results, `cusage --json`, or the "
    "Admin API's POST /teams/filtered-usage-events"
)


def _cusage_rows(rows: list[Any]) -> dict[str, Any]:
    by_model: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("model") or "?")
        acc = by_model.setdefault(
            name,
            {"model": name, "requests": 0, "cost_cents": 0.0}
            | dict.fromkeys(CURSOR_CATEGORIES, 0),
        )
        acc["requests"] += int(row.get("requests") or 0)
        acc["cost_cents"] += float(row.get("cost_cents") or 0)
        for key in CURSOR_CATEGORIES:
            acc[key] += int(row.get(key) or 0)
    models = sorted(by_model.values(), key=lambda r: r["cost_cents"], reverse=True)
    return {
        "format": "cusage",
        "requests": sum(r["requests"] for r in models),
        "tokens": {k: sum(r[k] for r in models) for k in CURSOR_CATEGORIES},
        "cost_cents": sum(r["cost_cents"] for r in models),
        "by_model": models,
    }


_AGENT_USAGE_FIELDS = {
    "input": "inputTokens",
    "cache_write": "cacheWriteTokens",
    "cache_read": "cacheReadTokens",
    "output": "outputTokens",
}


def _agent_results(usages: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "format": "cursor-agent",
        "requests": len(usages),
        "tokens": {
            key: sum(int(u.get(field) or 0) for u in usages)
            for key, field in _AGENT_USAGE_FIELDS.items()
        },
        "cost_cents": None,
        "by_model": [],
    }


def summarize_cursor_usage_text(text: str) -> dict[str, Any] | None:
    """Report Cursor usage data, or return None when *text* is neither shape.

    ``cusage --json`` is one object with an ``events`` list of per-model rows.
    ``cursor-agent`` writes one ``{"type": "result", "usage": {...}}`` line per
    run, its ``inputTokens`` already net of cache.
    """
    try:
        whole = json.loads(text)
    except ValueError:
        whole = None
    if isinstance(whole, dict) and isinstance(whole.get("events"), list):
        report = _cusage_rows(whole["events"])
    else:
        usages = []
        for line in text.splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if (
                isinstance(entry, dict)
                and entry.get("type") == "result"
                and isinstance(entry.get("usage"), dict)
                # Claude's stream-json result line has snake_case usage keys.
                and any(f in entry["usage"] for f in _AGENT_USAGE_FIELDS.values())
            ):
                usages.append(entry["usage"])
        if not usages:
            return None
        report = _agent_results(usages)
    total = sum(report["tokens"].values())
    report["token_shares"] = (
        {k: v / total for k, v in report["tokens"].items()} if total else {}
    )
    return report


def render_cursor_usage(report: dict[str, Any]) -> str:
    """Format a Cursor usage report as a short table."""
    labels = {
        "input": "uncached input",
        "cache_write": "cache write",
        "cache_read": "cache read",
        "output": "output",
    }
    count = report["requests"]
    noun = "request" if count == 1 else "requests"
    out = [f"Cursor usage ({report['format']}): {count} {noun}", ""]
    out.append(f"{'category':<16}{'tokens':>16}{'token share':>13}")
    for key in CURSOR_CATEGORIES:
        share = report["token_shares"].get(key, 0.0)
        out.append(f"{labels[key]:<16}{report['tokens'][key]:>16,}{share:>13.1%}")
    out.append("")
    out.append(
        "Shares weigh tokens, not price: Cursor reports no cache-write duration "
        "and its cost includes the Cursor Token Rate."
    )
    if report["cost_cents"] is not None:
        out.append(f"Cost: ${report['cost_cents'] / 100:,.2f}")
    if report["by_model"]:
        out.append("By model:")
        for row in report["by_model"]:
            out.append(
                f"  {row['model'][:30]:<31}{row['requests']:>6} req  "
                f"${row['cost_cents'] / 100:>9,.2f}  "
                f"cache read {row['cache_read']:,}"
            )
    return "\n".join(out)


def render(report: dict[str, Any]) -> str:
    """Format the report as a short table."""
    if report["format"] == "cursor":
        return (
            "This is a Cursor transcript. Cursor records no token usage or tool "
            "results in it. Run this script on Cursor's usage data instead: "
            + _CURSOR_SOURCES
            + "."
        )
    total = sum(report["units"].values())
    # Nothing priced: a units column of zeros would read as a real cost.
    priced = bool(report["shares"]) or not report["unpriced_models"]
    out = [f"Requests: {report['requests']}", ""]
    out.append(f"{'category':<16}{'tokens':>14}{'input units':>14}{'share':>8}")
    for key in CATEGORIES:
        if priced:
            share = report["shares"].get(key, 0.0)
            units_cols = f"{report['units'][key]:>14,.0f}{share:>8.1%}"
        else:
            units_cols = f"{'unknown':>14}{'unknown':>8}"
        out.append(f"{_LABELS[key]:<16}{report['tokens'][key]:>14,}{units_cols}")
    tools = report["tool_results"]
    if tools["reread_units"] is None or not priced:
        reread_text = "unknown"
    else:
        reread_share = tools["reread_units"] / total if total else 0.0
        reread_text = (
            f"{tools['reread_units']:,.0f} units, {reread_share:.1%} of the session"
        )
    out += [
        "",
        f"Tool results: {tools['count']}, about {tools['tokens']:,} tokens. "
        f"Cache reads spent re-reading tool results: {reread_text}.",
    ]
    if report["unpriced_models"]:
        out.append(
            f"No known price ratio for {', '.join(report['unpriced_models'])}: "
            f"its {report['unpriced_tokens']:,} tokens are left out of the units, "
            "and re-reads on its requests are unknown."
        )
    if report["top_tool_results"]:
        out.append("Costliest to keep in context:")
        for row in report["top_tool_results"]:
            units = row["reread_units"]
            units_text = "units unknown" if units is None else f"{units:,.0f} units"
            out.append(
                f"  {row['tool']:<12}{row['tokens']:>9,} tokens, "
                f"re-read {row['rereads']} times, {units_text}"
            )
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    """Print the spend report for one transcript."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("transcript", help="transcript, Cursor usage file, or -")
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.transcript == "-":
            text = sys.stdin.read()
        else:
            text = Path(args.transcript).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        print(f"session_cost: cannot read {args.transcript}: {exc}", file=sys.stderr)
        return 2
    try:
        cursor = summarize_cursor_usage_text(text)
    except (TypeError, ValueError) as exc:
        print(f"session_cost: unreadable Cursor usage field: {exc}", file=sys.stderr)
        return 2
    if cursor is not None:
        print(
            json.dumps(cursor, indent=2) if args.json else render_cursor_usage(cursor)
        )
        return 0
    report = summarize(text.splitlines(), top=args.top)
    print(json.dumps(report, indent=2) if args.json else render(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
