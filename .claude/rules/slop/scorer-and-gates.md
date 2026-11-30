---
paths:
  - "scripts/slop_score.py"
  - ".slop-config.yaml"
  - ".github/workflows/slop-check.yml"
  - ".pre-commit-config.yaml"
  - "plugins/scribe/**"
---

# Slop: how the scorer reads a file, and the four modes

It takes files or directories, reports every category with a
file and a line, and exits 0. It carries what the merge gate
declines to score: the low-confidence categories
(the softer anthropomorphism verbs) and the
opt-in ones (`negative_definition`, `contrastive_scaffold`,
`over_explanation`), plus the per-document negation-density
reading. Those are surfaced for a person to judge and are
labeled `(low)` or `(medium)` in the output. Never auto-rewrite
one.

`--python` adds `.py` files to a directory sweep and scores their
comments and docstrings, which is where half of this behavior lives. A
caller passing a file list needs no flag: a `.py` path named directly is
always read that way. So is a Rust, Kotlin, TypeScript, JavaScript,
Java, Go or Swift path, read as its `//` and `/* */` comments with
string literals skipped. No directory sweep reaches those: an audit of
a diff names the files it changed.

A code file's score is floored at 150 words, because under that the number
measures its denominator. The score is weighted hits per 100 words and
a tier 1 hit is worth 3. A module with 14 words of docstring and one
finding scored 21.43 against 1.55 for a 1029-word ADR carrying twelve.
150 is the lowest floor at which every surviving file in a six-plugin
sweep carries at least three findings. The floor gates only: `--audit`
reports every finding, because a finding is true however little prose
surrounds it.

That sweep now puts 12 files over 3.0 rather than the 37 the raw
number gave, and 8 of the 12 are markdown that a `plugins/` sweep
always saw, now held by a count ceiling. Of the 4 Python files left,
2 are tests whose scenario docstrings use "X, not Y" as precision
about what is under test, which is the rationale register and correct.

Notation is the shape to leave alone, and it is code that happens to
sit in prose: an arrow in a mapping table
(`memory_palace/corpus/integration_policy.py:28`), a plus in a formula
(`scribe/tape_generator.py:294`), and a character quoted because the
code matches it (`scribe/negation.py:39`). Code marked the RST way,
with two backticks, is stripped before scoring.

`scripts/slop_score.py --threshold 3.0 docs book/src` is the
same script in gate mode, which is what CI runs on those two
directories. `--ratchet REF` is the third mode: it fails a file only
when it scores over the threshold and higher than its version at
`REF`. The pre-commit hook runs it against `HEAD` on staged markdown,
and CI runs it against the merge base on the markdown a PR changed.
Documents that define patterns are skipped through `exclude_patterns`
in `.slop-config.yaml`. `--max-over N` is the fourth mode: CI runs it
on `plugins/` and fails when more than N files score over the
threshold, so the count can fall and never rise. Auditing reports.
Scoring, ratcheting and the ceiling gate. Do not conflate them.
