# ADR-0032: Style Rules Are Enforced by the Detector After Drafting

**Date**: 2026-11-29
**Status**: Accepted
**Deciders**: Claude Night Market maintainers
**Related**: ADR-0024 (record-based stop), `.claude/rules/bounded-autonomy.md`

## Context

The maintainer asked for the stiff "AI voice" to be fixed with blunt
rules: install the unslop or stop-slop skill, put banned phrases,
contrast cliches, em dash bans, word caps, answer-first and "push
back" into CLAUDE.md, and build a voice skill from one's own writing.
A tome research session (c63a2875, two passes over code, discourse,
academic, web and TRIZ channels) tested each against published work.
GitHub code search, Reddit and Semantic Scholar did not search cleanly.
The r/claude consensus the brief cites is unverified here.

## What the evidence says

**A ban list in the drafting context has a cost, and the size of the
cost is mixed.** Banning one punctuation mark or common word cut
response comprehensiveness 14-48% across seven models, confirmed by
human raters, and two-pass generation recovered 59-96% of the length
(arXiv 2604.13006). A "do not use X" instruction fails more as X gets
likelier, from 5% to 44% of samples, and naming X can raise its
probability (arXiv 2601.08070, one 7B model, single words). Against
that, short bans on filler words raised reasoning accuracy over an
83.0% control across six models (arXiv 2604.02699). An em dash ban
fails in some models (arXiv 2603.27006), and a practitioner's ban
produced parentheses in its place.

**Answer-first helps the reader only after the reasoning.**
Answer-first output costs accuracy, up to a 67% relative drop (arXiv
2601.22035), and answer-first schemas cause steep drops where
reasoning-first ones match free-form (Structure Tax, AACL 2026). A
result-then-justify layout scored 5.3 points above chain of thought
(arXiv 2601.07233): it orders what the reader sees, after the reasoning.

**A plain "do not be sycophantic" rule is weak.** It gave moderate
reductions and could backfire. Asking the model to answer under the
opposite assumption drove sycophancy near zero (arXiv 2604.02423), and
restating the user's claim as a question beat the plain rule (arXiv
2602.23971).

**Samples beat descriptions for voice, within limits.** Few-shot
excerpts matched style up to 23.5x more often than zero-shot (arXiv
2509.24930), imitation falls off in informal writing (arXiv
2509.14543), and any LLM rewrite pulls text toward one polished
register (arXiv 2604.22142).

**None of the external skills shows a measured writing gain.** The
two with real evaluations report a no-ship and a missed criterion
(`scribe:slop-detector` module `external-skills.md`).

## Decision

1. The slop catalog is kept in `en.yaml` and the detector. A draft is
   written against a short positive core, audited, and then only the
   flagged spans are rewritten.
2. The always-loaded rule `.claude/rules/slop-scan-for-docs.md` keeps
   the gates and the core. Its pattern lists load through `paths:` only
   when markdown, the scorer or the detector is in play.
3. "Lead with the answer" means the finished text's order.
4. Anti-sycophancy is two procedures in `imbue:rigorous-reasoning`.
5. Voice profiles carry exemplars, a banned list applied after drafting,
   and a preserve list the cleanup pass respects.
6. The blunt rules as the brief wrote them go into the project
   `CLAUDE.md` too, at the maintainer's choice, with a caveat pointing
   here. They are the measurable thing to remove first if long-form
   output turns thin.

## Consequences

- Drafting prompts carry fewer tokens of bans, and the detector carries
  the same coverage as before plus the gaps unslop exposed.
- A rule that the detector cannot express (rhythm, a uniform sentence
  skeleton) has no enforcement path and stays guidance.
- The pull between decision 1 and decision 6 is deliberate. Comparing
  long-form output with and without the CLAUDE.md block, judged
  pairwise (arXiv 2604.13006 found single-answer judging missed most of
  the loss), is the test that settles it.

## Built later, at the owner's request

A meaning-preservation validator, a stylometric voice-drift gate and a
replacement per catalog pattern came from TRIZ analogies, which are
hypotheses rather than evidence. This ADR first deferred them until a
measured need. The owner asked for them on 2026-11-29, and a war-room
review narrowed each before it was built. No external model was
reachable, and the panel was Claude-only (Sonnet, Fable and Opus). One
model family's agreement is weaker evidence than a mixed panel's.

- `scribe.preservation` checks that a revision kept the draft's
  numbers, code, links, paths, versions and arXiv ids, and exits 1 on a
  loss. It is named for what it checks: a flipped verb keeps every
  token and passes.
- `scribe.voice_drift` reports contractions, first-person pronouns,
  function words and sentence length that a revision moved. It is a
  report, never a gate, and always exits 0. A flag asks a person to
  compare the versions, since another rewrite pulls the same way. Its
  cutoffs (30% and 5, a 150-word floor) are uncalibrated.
- `--audit` prints a one-line fix under each high-confidence finding.

The Red Team dissent stands: none of the three has the measured need
this ADR asked for, and the owner's request is the need recorded. If
either check flags more than one draft in five in use, its cutoffs are
wrong, and they move on data rather than by hand.
