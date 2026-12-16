# Dreaming: Consolidating Across Sessions

`dream` mines the last N sessions, stores their digests, and reports the
fingerprints whose graduation score clears a tier:

```bash
python3 self_improve.py dream --sessions 10 --min-tier 2
```

The score is the friction-detector formula: the sum of weight times
recency, divided by the number of sessions the fingerprint appeared in.
Tier 2 starts at 6.0 and tier 3 at 12.0.

## Why consolidate at all

A single trace overfits. A coding agent handed one failure tends to fix
that failure's surface. Several sessions show which problems are the
harness's and which were the task's. Anthropic calls its version of this
"dreaming": reviewing transcripts offline, correcting notes that were
wrong, and promoting what held up into the context of later sessions
([components of agent memory][memory]). The same article lists the costs.
An incorrect note "can be carried into every session". One wiki grew to
1.77 times the size of the corpus it summarized. Consolidation also
consumes compute. Those costs are why this mode reports and does not
write.

Systems theory gives the threshold logic. In Ashby's ultrastable system,
a slow second loop changes the fast loop's parameters only when an
essential variable leaves its limits. A tier is that limit, so a
fingerprint below it is logged and left alone.

## Running it unattended

Nothing here schedules itself. To consolidate overnight, a person can
schedule `/abstract:self-improve --dream` with `/schedule` or cron. An
unattended run should stop at proposals. The apply step edits the
harness, so it belongs in a session someone reads, and in this
repository it belongs in a pull request (ADR-0029).

[memory]: https://www.anthropic.com/engineering/components-of-agent-memory
