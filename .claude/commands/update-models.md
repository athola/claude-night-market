---
description: Sweep model IDs, prices, and harness behavior after a model release or Claude Code update
usage: /update-models [--check-only]
---

# Update Models and Harness References

Run `Skill(night-market-model-and-harness-updates)` end to end. It covers
the references that go stale on a rolling basis: Anthropic model IDs and
prices, external vendor model pins in conjure, effort and tier
vocabularies, hook events, and harness behavior that plugins depend on.

This command is the entry point for the repo's `/update-*` family. The
others cover code, docs, CI, and dependencies. This one covers upstream
models and the harness.

## Arguments

- `--check-only` - Run step 1 and report drift. Change nothing.

## Steps

1. Detect: `python3 scripts/check_upstream_drift.py`. Exit 0 with no
   `--check-only` means nothing shipped since the ledger. Stop there.
2. Research, sweep, and prove as the skill's modules describe. Release
   notes and model cards are mandatory sources, and each applied claim
   needs a source URL.
3. Record the new watermark in `.claude/upstream-baseline.json` with
   `record_migration`, and capture `from_state` before mutating.

## Exit Criteria

- [ ] `python3 scripts/check_upstream_drift.py` exits 0.
- [ ] `python3 scripts/check_agent_model_matrix.py` exits 0.
- [ ] The test suites of every plugin touched pass.
- [ ] The ledger's `last_migration` names this run, or `--check-only`
      reported the drift and changed nothing.
