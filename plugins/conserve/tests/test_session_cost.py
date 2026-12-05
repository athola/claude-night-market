"""Tests for scripts/session_cost.py, the session spend ledger.

Feature: show where a Claude Code session's spend went

    As a user deciding whether to compress tool output
    I want the spend split into cache writes, cache reads and output,
    and the re-read cost of each tool result
    So that I compress what costs money, not what merely has many tokens

Billed-run studies found token and cost reduction weakly correlated
(arXiv 2607.12161, r = 0.15) because cache creation and reads dominate.
"""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "session_cost.py"


@pytest.fixture(scope="module")
def ledger():
    spec = importlib.util.spec_from_file_location("session_cost", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assistant(
    msg_id: str,
    *,
    model: str = "claude-sonnet-4-6",
    tool_uses: tuple[tuple[str, str], ...] = (),
    **counts: int,
) -> str:
    inp, read, out = counts.get("inp", 0), counts.get("read", 0), counts.get("out", 0)
    write_5m, write_1h = counts.get("write_5m", 0), counts.get("write_1h", 0)
    usage = {
        "input_tokens": inp,
        "cache_creation_input_tokens": write_5m + write_1h,
        "cache_read_input_tokens": read,
        "output_tokens": out,
        "cache_creation": {
            "ephemeral_5m_input_tokens": write_5m,
            "ephemeral_1h_input_tokens": write_1h,
        },
    }
    content = [{"type": "tool_use", "id": tid, "name": name} for tid, name in tool_uses]
    return json.dumps(
        {
            "type": "assistant",
            "message": {
                "id": msg_id,
                "model": model,
                "usage": usage,
                "content": content,
            },
        }
    )


def _tool_result(tool_use_id: str, text: str) -> str:
    return json.dumps(
        {
            "type": "user",
            "message": {
                "content": [
                    {"type": "tool_result", "tool_use_id": tool_use_id, "content": text}
                ]
            },
        }
    )


COMPACT = json.dumps({"type": "system", "subtype": "compact_boundary"})


class TestUsageTotals:
    """Usage is summed once per request and weighted by category."""

    def test_a_message_logged_once_per_content_block_is_counted_once(
        self, ledger
    ) -> None:
        """A repeated message counts once.

        GIVEN one assistant message written three times, as Claude Code does
        WHEN the ledger sums usage
        THEN it counts that message's usage once.
        """
        line = _assistant("m1", inp=10, read=1_000, out=50)
        report = ledger.summarize([line, line, line])

        assert report["requests"] == 1
        assert report["tokens"]["cache_read"] == 1_000
        assert report["tokens"]["output"] == 50

    def test_categories_are_weighted_in_base_input_units(self, ledger) -> None:
        """Each category is weighted by its price multiple.

        GIVEN a Sonnet 4.6 request with every category
        WHEN weighted
        THEN 5m writes cost 1.25x, 1h writes 2x, reads 0.1x, output 5x.
        """
        line = _assistant(
            "m1", inp=100, write_5m=400, write_1h=100, read=10_000, out=20
        )
        units = ledger.summarize([line])["units"]

        assert units == {
            "input": 100,
            "cache_write_5m": 500,
            "cache_write_1h": 200,
            "cache_read": 1_000,
            "output": 100,
        }

    def test_shares_sum_to_one(self, ledger) -> None:
        """Shares are fractions of the weighted total, not of raw tokens."""
        line = _assistant("m1", inp=100, write_1h=100, read=10_000, out=20)
        shares = ledger.summarize([line])["shares"]

        assert sum(shares.values()) == pytest.approx(1.0)
        assert shares["cache_read"] == pytest.approx(1_000 / 1_400)

    @pytest.mark.parametrize(
        ("model", "rate"),
        [
            ("claude-fable-5-2", 0.025),
            ("claude-mythos-5-1", 0.025),
            ("claude-opus-5-5", 0.05),
            ("claude-sonnet-5-5", 0.05),
            ("claude-opus-5", 0.1),
            ("claude-haiku-4-5", 0.1),
            ("claude-some-future-model", 0.1),
        ],
    )
    def test_cache_reads_use_the_model_rate(self, ledger, model, rate) -> None:
        """Cache reads are 0.1x on most models and lower on a few."""
        line = _assistant("m1", model=model, read=1_000)
        assert ledger.summarize([line])["units"]["cache_read"] == pytest.approx(
            1_000 * rate
        )

    @pytest.mark.parametrize(
        ("model", "rates"),
        [
            # docs.z.ai/guides/overview/pricing.md: 1.40 in, 0.26 cached,
            # 4.40 out, cache storage free
            ("glm-5.3", (0.26 / 1.40, 1.0, 1.0, 4.40 / 1.40)),
            ("GLM-5.2", (0.26 / 1.40, 1.0, 1.0, 4.40 / 1.40)),
            # platform.moonshot.ai pricing table: 2.00 / 0.20 / 2.00 5m,
            # 4.00 1h / 10.00 out
            ("kimi-k3.1-pro", (0.1, 1.0, 2.0, 5.0)),
            # api-docs.deepseek.com pricing: 1.32 / 0.044 / 3.96
            ("deepseek-v4-pro", (0.044 / 1.32, 1.0, 1.0, 3.0)),
            ("deepseek-flash", (0.006 / 0.30, 1.0, 1.0, 4.0)),
            # platform.minimax.io pricing: M3.1-Flash 0.15 / 0.015 / 0.60
            ("MiniMax-M3.1-Flash", (0.1, 1.0, 1.0, 4.0)),
            ("MiniMax-M3", (0.2, 1.0, 1.0, 4.0)),
        ],
    )
    def test_anthropic_compatible_providers_use_their_own_ratios(
        self, ledger, model, rates
    ) -> None:
        """Models served through Claude Code's endpoint swap are priced.

        GIVEN a model id from a provider with an Anthropic-compatible
        endpoint and a published price list
        THEN its read, write and output multiples come from that list,
        and a provider that lists no write price bills writes as input
        """
        read, write_5m, write_1h, output = rates
        line = _assistant("m1", model=model, inp=100, read=1_000, write_5m=10, out=50)
        units = ledger.summarize([line])["units"]
        assert units["cache_read"] == pytest.approx(1_000 * read)
        assert units["cache_write_5m"] == pytest.approx(10 * write_5m)
        assert units["output"] == pytest.approx(50 * output)
        assert ledger.model_rates(model).cache_write_1h == pytest.approx(write_1h)

    def test_a_non_claude_model_has_no_rate(self, ledger) -> None:
        """The ratios are Claude's price list, not anyone else's.

        GLM run through the claude binary writes glm-* model ids.
        """
        assert ledger.model_rates("glm-5.1") is None

    def test_a_flash_model_is_not_priced_as_its_parent(self, ledger) -> None:
        """glm-5.3-flash has its own price and no published cache-read one.

        Matching by prefix gave it glm-5.3's ratios.
        """
        assert ledger.model_rates("glm-5.3-flash") is None
        assert ledger.model_rates("glm-5.3") is not None
        assert ledger.model_rates("") is None

    def test_unpriced_requests_are_left_out_of_units_and_named(self, ledger) -> None:
        """An unknown model's tokens are counted but not priced.

        GIVEN one Claude request and one GLM request
        WHEN the ledger weighs them
        THEN units and shares cover the Claude request only
        AND the report names the GLM model and its tokens.
        """
        lines = [
            _assistant("m1", inp=100, out=10),
            _assistant("m2", model="glm-5.1", inp=1_000, read=5_000, out=200),
        ]
        report = ledger.summarize(lines)

        assert report["tokens"]["input"] == 1_100
        assert report["units"]["input"] == 100
        assert report["units"]["cache_read"] == 0
        assert report["units"]["output"] == pytest.approx(50.0)
        assert sum(report["shares"].values()) == pytest.approx(1.0)
        assert report["unpriced_models"] == ["glm-5.1"]
        assert report["unpriced_tokens"] == 6_200

    def test_a_zero_usage_unknown_model_is_not_flagged(self, ledger) -> None:
        """A request that bills nothing needs no price."""
        lines = [_assistant("m1", inp=10), _assistant("m2", model="<synthetic>")]
        report = ledger.summarize(lines)

        assert report["unpriced_models"] == []

    def test_writes_without_a_split_count_as_5m(self, ledger) -> None:
        """Older usage records carry no 5m/1h split. The cheaper rate is assumed."""
        raw = json.loads(_assistant("m1", write_5m=0, write_1h=0))
        raw["message"]["usage"] = {"cache_creation_input_tokens": 80}
        report = ledger.summarize([json.dumps(raw)])

        assert report["tokens"]["cache_write_5m"] == 80

    def test_malformed_and_foreign_lines_are_skipped_and_counted(self, ledger) -> None:
        """A torn or non-object line is reported, not fatal. A blank line is ignored."""
        lines = ["not json", "[1, 2]", "", _assistant("m1", out=5)]
        report = ledger.summarize(lines)

        assert report["requests"] == 1
        assert report["skipped_lines"] == 2

    def test_an_empty_transcript_reports_zeros(self, ledger) -> None:
        """No requests means no shares to divide, rather than a ZeroDivisionError."""
        report = ledger.summarize([])

        assert report["requests"] == 0
        assert report["shares"] == {}
        assert report["top_tool_results"] == []


class TestToolResultRereads:
    """A tool result costs a cache read on every request that resends it."""

    def test_reread_cost_counts_only_requests_after_the_first_send(
        self, ledger
    ) -> None:
        """Re-reads start after the request that first sends a result.

        GIVEN a 4,000-char Read result followed by three requests
        WHEN costed
        THEN the first request writes it and the next two re-read it:
        1,000 tokens x 2 reads x 0.1.
        """
        lines = [
            _assistant("m0", tool_uses=(("t1", "Read"),)),
            _tool_result("t1", "x" * 4_000),
            _assistant("m1"),
            _assistant("m2"),
            _assistant("m3"),
        ]
        top = ledger.summarize(lines)["top_tool_results"]

        assert top == [
            {
                "tool": "Read",
                "tokens": 1_000,
                "rereads": 2,
                "reread_units": pytest.approx(200.0),
            }
        ]

    def test_rereads_by_an_unpriced_request_are_unknown(self, ledger) -> None:
        """A re-read on a request with no known rate has no unit cost.

        GIVEN a result re-read by a GLM request
        WHEN costed
        THEN its reread_units are None, and the table says unknown.
        """
        lines = [
            _assistant("m0", tool_uses=(("t1", "Read"),)),
            _tool_result("t1", "x" * 4_000),
            _assistant("m1"),
            _assistant("m2", model="glm-5.1", read=1_000),
        ]
        report = ledger.summarize(lines)

        assert report["top_tool_results"][0]["reread_units"] is None
        assert report["tool_results"]["reread_units"] is None
        assert report["tool_results"]["reread_unknown"] == 1
        table = ledger.render(report)
        assert "units unknown" in table
        assert "re-reading tool results: unknown" in table
        assert "glm-5.1" in table

    def test_an_all_unpriced_transcript_prints_no_zero_units(self, ledger) -> None:
        """With nothing priced, the units column says unknown, not 0."""
        lines = [_assistant("m1", model="glm-5.1", inp=1_000, out=200)]
        table = ledger.render(ledger.summarize(lines))

        assert "unknown" in table
        assert " 0.0%" not in table

    def test_rate_follows_the_final_usage_of_a_repeated_message(self, ledger) -> None:
        """A message logged first with zero usage, then with tokens, is unpriced.

        Claude Code writes one message per content block, and an early
        line can carry zero usage. The re-read rate and the units must
        both come from the counts the ledger keeps.
        """
        lines = [
            _assistant("m0", tool_uses=(("t1", "Read"),)),
            _tool_result("t1", "x" * 4_000),
            _assistant("m1"),
            _assistant("m2", model="glm-5.1"),
            _assistant("m2", model="glm-5.1", read=1_000),
        ]
        report = ledger.summarize(lines)

        assert report["unpriced_models"] == ["glm-5.1"]
        assert report["top_tool_results"][0]["reread_units"] is None

    def test_a_compaction_ends_the_rereads(self, ledger) -> None:
        """After compact_boundary the old results are no longer in the prompt."""
        lines = [
            _assistant("m0", tool_uses=(("t1", "Bash"),)),
            _tool_result("t1", "y" * 400),
            _assistant("m1"),
            _assistant("m2"),
            COMPACT,
            _assistant("m3"),
            _assistant("m4"),
        ]
        top = ledger.summarize(lines)["top_tool_results"]

        assert top[0]["rereads"] == 1

    def test_results_are_ranked_by_reread_cost_and_capped(self, ledger) -> None:
        """Ranking is by re-read cost; totals still cover every result."""
        lines = [
            _assistant("m0", tool_uses=(("a", "Grep"), ("b", "Bash"), ("c", "Read"))),
            _tool_result("a", "a" * 400),
            _tool_result("b", "b" * 40_000),
            _tool_result("c", "c" * 4_000),
            _assistant("m1"),
            _assistant("m2"),
        ]
        report = ledger.summarize(lines, top=2)

        assert [row["tool"] for row in report["top_tool_results"]] == ["Bash", "Read"]
        assert report["tool_results"]["count"] == 3
        assert report["tool_results"]["tokens"] == 11_100

    def test_text_blocks_in_a_list_result_are_counted(self, ledger) -> None:
        """Only text blocks count toward size; image data is not prompt text."""
        raw = json.loads(_tool_result("t1", ""))
        raw["message"]["content"][0]["content"] = [
            {"type": "text", "text": "z" * 800},
            {"type": "image", "source": {"data": "ignored"}},
        ]
        lines = [_assistant("m0", tool_uses=(("t1", "Read"),)), json.dumps(raw)]

        assert ledger.summarize(lines)["tool_results"]["tokens"] == 200


class TestCommandLine:
    """The script prints a table or JSON and fails cleanly."""

    def test_json_flag_prints_the_report(self, ledger, tmp_path, capsys) -> None:
        """--json prints the same report summarize() returns."""
        transcript = tmp_path / "s.jsonl"
        transcript.write_text(_assistant("m1", read=1_000, out=10) + "\n")

        assert ledger.main([str(transcript), "--json"]) == 0
        assert json.loads(capsys.readouterr().out)["requests"] == 1

    def test_table_names_each_category_and_the_reread_share(
        self, ledger, tmp_path, capsys
    ) -> None:
        """The default table labels every category and the re-read share."""
        transcript = tmp_path / "s.jsonl"
        transcript.write_text(
            "\n".join(
                [
                    _assistant("m0", read=500, tool_uses=(("t1", "Read"),)),
                    _tool_result("t1", "x" * 4_000),
                    _assistant("m1", read=1_500),
                    _assistant("m2", read=2_500),
                ]
            )
        )

        assert ledger.main([str(transcript)]) == 0
        out = capsys.readouterr().out
        for label in ("cache read", "cache write", "output", "Read"):
            assert label in out
        assert "re-reading tool results" in out

    def test_a_missing_file_exits_2(self, ledger, tmp_path, capsys) -> None:
        """An unreadable transcript is a usage error on stderr, exit 2."""
        assert ledger.main([str(tmp_path / "absent.jsonl")]) == 2
        assert "absent.jsonl" in capsys.readouterr().err


# Probe-shaped Cursor transcript (cursor-agent 2026.11.19): role and message
# only, with no usage and no tool results.
_CURSOR_TRANSCRIPT = [
    json.dumps(
        {"role": "user", "message": {"content": [{"type": "text", "text": "q"}]}}
    ),
    json.dumps(
        {
            "role": "assistant",
            "message": {
                "content": [{"type": "tool_use", "name": "Shell", "input": {}}]
            },
        }
    ),
    json.dumps({"type": "turn_ended", "status": "success"}),
]


class TestCursorTranscripts:
    """Cursor transcripts carry no usage, which must be said, not shown as zero."""

    def test_a_cursor_transcript_is_named(self, ledger) -> None:
        """A zero-request report from a Cursor file would read as a free session."""
        report = ledger.summarize(_CURSOR_TRANSCRIPT)

        assert report["format"] == "cursor"
        assert report["requests"] == 0

    def test_a_claude_transcript_is_named(self, ledger) -> None:
        """Format is reported for every transcript, so --json readers can branch."""
        assert ledger.summarize([_assistant("m1", out=1)])["format"] == "claude"

    def test_the_table_points_a_cursor_user_at_the_dashboard(
        self, ledger, tmp_path, capsys
    ) -> None:
        """The table says why there is nothing to count and where usage lives."""
        transcript = tmp_path / "cursor.jsonl"
        transcript.write_text("\n".join(_CURSOR_TRANSCRIPT))

        assert ledger.main([str(transcript)]) == 0
        out = capsys.readouterr().out
        assert "Cursor" in out
        assert "usage" in out.lower()
        assert "cache read" not in out


# Shapes from real files on 2026-11-20: `cusage --json` (~/cusage-rs, which
# reads Cursor's dashboard API) and `cursor-agent -p --output-format json`.
_CUSAGE = {
    "events": [
        {
            "date": "2026-11-19",
            "model": "claude-opus-5-5-high",
            "requests": 19,
            "input": 600,
            "output": 200_000,
            "cache_write": 3_000_000,
            "cache_read": 60_000_000,
            "cost_cents": 4_778.0,
        },
        {
            "date": "2026-11-20",
            "model": "claude-opus-5-5-high",
            "requests": 5,
            "input": 100,
            "output": 40_000,
            "cache_write": 500_000,
            "cache_read": 11_000_000,
            "cost_cents": 879.0,
        },
        {
            "date": "2026-11-20",
            "model": "grok-bot-default",
            "requests": 17,
            "input": 400,
            "output": 10_000,
            "cache_write": 278_000,
            "cache_read": 1_400_000,
            "cost_cents": 132.0,
        },
    ],
    "summary": {"membershipType": "enterprise"},
}


def _agent_result(inp: int, out: int, read: int, write: int) -> str:
    return json.dumps(
        {
            "type": "result",
            "subtype": "success",
            "result": "OK",
            "usage": {
                "inputTokens": inp,
                "outputTokens": out,
                "cacheReadTokens": read,
                "cacheWriteTokens": write,
            },
        }
    )


class TestCursorUsage:
    """Cursor's own usage data carries the cache split its transcripts lack."""

    def test_cusage_json_is_summed_per_model(self, ledger) -> None:
        """Rows for the same model on different days fold into one row."""
        report = ledger.summarize_cursor_usage_text(json.dumps(_CUSAGE))

        assert report["format"] == "cusage"
        assert report["requests"] == 41
        assert report["tokens"]["cache_read"] == 72_400_000
        assert report["cost_cents"] == pytest.approx(5_789.0)
        models = {row["model"]: row for row in report["by_model"]}
        assert models["claude-opus-5-5-high"]["requests"] == 24
        assert report["by_model"][0]["model"] == "claude-opus-5-5-high"

    def test_shares_are_token_shares(self, ledger) -> None:
        """Cursor folds its Token Rate into cost, so shares weigh tokens only."""
        report = ledger.summarize_cursor_usage_text(json.dumps(_CUSAGE))
        total = sum(report["tokens"].values())

        assert report["token_shares"]["cache_read"] == pytest.approx(72_400_000 / total)
        assert sum(report["token_shares"].values()) == pytest.approx(1.0)

    def test_cursor_agent_results_are_summed(self, ledger) -> None:
        """Each headless run ends in one result line whose usage excludes cache."""
        text = "\n".join(
            [_agent_result(4, 4, 9_342, 28_409), _agent_result(1, 2, 3, 4)]
        )
        report = ledger.summarize_cursor_usage_text(text)

        assert report["format"] == "cursor-agent"
        assert report["requests"] == 2
        assert report["tokens"] == {
            "input": 5,
            "cache_write": 28_413,
            "cache_read": 9_345,
            "output": 6,
        }
        assert report["cost_cents"] is None

    def test_a_claude_transcript_is_not_taken_for_cursor_usage(self, ledger) -> None:
        """Only the two Cursor shapes match, so transcripts keep their path."""
        assert ledger.summarize_cursor_usage_text(_assistant("m1", out=1)) is None

    def test_a_claude_stream_json_result_line_is_not_cursor_usage(self, ledger) -> None:
        """`claude -p --output-format stream-json` also ends in a result line.

        Its usage keys are snake_case, so reading it as Cursor reported a
        request with every category at zero.
        """
        result = json.dumps(
            {"type": "result", "usage": {"input_tokens": 5, "output_tokens": 2}}
        )
        text = "\n".join([_assistant("m1", out=2), result])

        assert ledger.summarize_cursor_usage_text(text) is None

    def test_a_non_numeric_cursor_field_exits_2_with_a_message(
        self, ledger, monkeypatch, capsys
    ) -> None:
        """A bad field is reported by name rather than as a traceback."""
        rows = {"events": [{"model": "m", "requests": "n/a"}]}
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(rows)))

        assert ledger.main(["-"]) == 2
        assert "n/a" in capsys.readouterr().err

    def test_main_reads_cusage_from_stdin(self, ledger, monkeypatch, capsys) -> None:
        """`cusage --json | session_cost.py -` is the intended pipeline."""
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(_CUSAGE)))

        assert ledger.main(["-"]) == 0
        out = capsys.readouterr().out
        assert "cache read" in out
        assert "claude-opus-5-5-high" in out
        assert "$57.89" in out

    def test_cursor_transcript_message_names_the_usage_sources(
        self, ledger, tmp_path, capsys
    ) -> None:
        """The message says where the cache split can be read instead."""
        transcript = tmp_path / "cursor.jsonl"
        transcript.write_text("\n".join(_CURSOR_TRANSCRIPT))

        ledger.main([str(transcript)])
        out = capsys.readouterr().out
        assert "--output-format json" in out
        assert "filtered-usage-events" in out
