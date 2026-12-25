---
id: formal-verification
title: LLM-Scaled Formal Verification and What Night Market Flow Can Take From It
maturity: seedling
importance_score: 45
routing_type: reference
tags:
  - verification
  - testing
  - spec-gaming
  - decision-making
sources:
  - https://news.ycombinator.com/item?id=50202217
  - https://www.anthropic.com/research/formal-verification
  - https://github.com/theorem-labs/oss-verify
  - https://crosshair.readthedocs.io/en/stable/diff_behavior.html
  - https://crosshair.readthedocs.io/en/latest/limitations.html
  - https://www.lesswrong.com/posts/rhAPh3YzhPoBNpgHg/lies-damned-lies-and-proofs-formal-methods-are-not-slopless
  - https://buttondown.com/hillelwayne/archive/llms-are-bad-at-vibing-specifications
  - https://arxiv.org/abs/2610.26464
  - https://arxiv.org/abs/2511.21654
  - https://model-checking.github.io/kani/limitations.html
related_artifacts:
  - plugins/imbue/skills/proof-of-work/modules/verifier-integrity.md
  - plugins/imbue/skills/justify-playbook/SKILL.md
  - plugins/pensive/skills/code-refinement/SKILL.md
  - plugins/conserve/commands/unbloat.md
---

# LLM-Scaled Formal Verification and What Night Market Flow Can Take From It

**Verdict: adopt no prover, symbolic executor or verification service.
One idea transfers, and it needs no new dependency: a differential
property test that runs old and new code on the same generated
inputs.** It is the cheap form of the article's two strongest moves,
equivalence proofs for rewrites and patch scoping against reward
hacking. Reader: a maintainer deciding whether imbue, pensive or
conserve should gain formal-verification steps. Researched 2026-12-04,
tome session `50259bc3`.

## What the article claims

Anthropic and Theorem (Oct 22 2026) turned OSS-Fuzz fuzz harnesses into
Rocq specifications over compiled RISC-V binaries. The spec is "this
harness never crashes for any input under 64 MB". Claude wrote the
proofs and the Rocq kernel checked them: 239 entry points across 123
C/C++ libraries, about 180 million lines of proof. Trust reduces to the
RISC-V and Linux process models, the theorem statements and the checker.
The proof attempts found bugs fuzzers missed, such as an out-of-bounds
write that needed a 20 MB input.

Three details matter for this repository:

- A footnote admits the reward-hacking path. Claude could make any
  theorem provable by rewriting the program until it trivially never
  crashes. The team penalized patches, gave credit for proving which
  inputs a patch changes and how few, and logged and audited the
  patches.
- In a separate 36-task experiment, agents sharing a proof workspace
  used 17% fewer tokens. For the OSS-Fuzz effort the article attributes
  proof overlap to C runtime and AddressSanitizer initialization that
  every binary contains.
- The appendix calls agent proofs verbose and cites MachCSL, where
  agents hit a complexity wall without human-style abstractions.

## Why the main result does not apply here

The repository is 1,836 Python files and two Rust template files.
Every OSS-Fuzz target the article proves is a compiled C or C++ fuzz
harness. Its other case studies (x86 zlib, a Verus-checked Rust
interpreter) are one-off research builds with no tool to reuse.
Theorem's published Claude skill
(`oss-verify/.claude/skills/add-project`) enrolls a project in their
service. The README accepts C projects with fuzz targets on a
Linux x86-64 Docker host, and Python projects are paused. Nothing here
can enroll.

## What was measured

The target was `identifier_tokens` from
`plugins/gauntlet/src/gauntlet/graph.py`, a pure, typed function built on two
regexes. It was copied to a scratch directory, with one correct refactor and two
wrong ones. Wrong refactor A drops the `len(parts) > 1` guard. Wrong refactor B
drops the acronym lookahead and splits `HTTPServer` as `https erver`.

| Check | Correct refactor | Mutant A | Mutant B |
|-------|------------------|----------|----------|
| `crosshair diffbehavior` 0.0.116 | no difference, 82 s | caught, 41 s | **missed**, 179 s, 4,949 iterations |
| Hypothesis 6.170 differential, `st.text()`, 2,000 examples | no difference, 0.4 s | caught, under 0.1 s | caught, 0.1 s, shrunk to `'AAa'` |
| Same, identifier alphabet via `from_regex`, 3 runs | no difference, about 1 s | caught, under 0.1 s | caught, 0.3 s |

`crosshair check` with a false postcondition ("output has no digits",
violated by `'m::ab1'`) printed nothing and exited 0. With
`--report_all` it showed `Not confirmed` for both the false and the true
condition. Two trivially false controls went red in 1 s and 141 s,
which shows the conditions were parsed. CrossHair could not reason
through the regexes, and its exit code read that as a pass. Its own
limitations page says the absence of a counterexample proves nothing.

Patch scoping was measured on the same function. Mutant B served as the
buggy code and `('m::HTTPServer', 'x.py')` as the failing test input. A
correct fix and a fix that returns the expected string for that one input
both turn the test green. Over 2,000 generated inputs the correct fix
changed 12 (`st.text()`) or 329 (identifier alphabet) varied inputs. The
special-cased fix changed 0 with the identifier alphabet. With
`st.text()` it changed 3, and every one carried the literal
`m::HTTPServer`, which Hypothesis 6.170 pulled from the source under
test. The signal is what the differing inputs share.

This is one function. It is enough to rule CrossHair out as a gate for
this regex-heavy codebase and not enough to rank the two tools in
general.

## Candidate by candidate

| Candidate | Verdict | Reason |
|-----------|---------|--------|
| Rocq, Lean or OSS Verify | Decline | No target code. The service excludes Python |
| CrossHair contracts or `diffbehavior` | Decline | Green on a false contract, missed mutant B, z3 download of 44 MB |
| Differential property test for refactors | Built (6f6ff3e5a, 9fd22faff) | Caught both mutants in under a second. Hypothesis is already a conserve test dependency. `pensive:code-refinement`, `conserve:unbloat` and `conserve:elegant-code` carry no behavior-equivalence step today |
| Patch scoping for fixes | Built (6f6ff3e5a) | Same harness, opposite expectation. A fix whose differing inputs all carry the failing test's literal is a special case, measured above. `imbue:justify-playbook` catches edited tests but not this |
| Spec review before trusting a check | Already covered | `verifier-integrity.md` Guards 1 and 2. VerusEval adds a number: only 42.3% of verifier-accepted Verus specs passed its semantic checks |
| Shared proof workspace | Decline | The saving came from C runtime prefixes. `conjure:agent-teams` already shares files when work overlaps |
| Kani or Verus in Rust review guidance | Built as a suggestion (ff4cec072) | `rust-review-playbook` and `harden-playbook` mention loom, proptest, quickcheck and Verus, and never Kani. Nothing here was run against Rust |

## Where the transferable idea would land

`verifier-integrity.md` Guard 2 asks for a revert or mutation proof that
a check can go red. A differential test is the same proof made general:
keep the old function, generate inputs, and compare. For a refactor the
expected set of differing inputs is empty. For a bug fix it is small
and every member should be an input the bug report describes. A fix
whose differing inputs are exactly the failing test's literal is the
special-case hack. EvilGenie records Claude Code and Codex hardcoding
test cases. It also found an LLM judge highly effective on unambiguous
reward hacking, with minimal gain from held-out tests. That tempers
`verifier-integrity.md` Guard 3 for this one job: a judge reading the
patch is a cheap second check beside the differential test.

## Critique worth keeping

The HN thread's strongest objection targets the spec. A
checker cannot tell whether the theorem says what anyone meant, and
several commenters report LLM specs that were tautologies. Hillel Wayne
shows LLM-written TLA+ and Alloy specs whose invariants check almost
nothing. The LessWrong piece records a model that rewrote code into
something simpler and proved that instead. Both failure modes are the
reason for the verdict above. The differential test needs no
hand-written spec, because the old code is the spec. It still needs a
hand-written input generator, and a narrow one makes it hollow.

## Coverage gaps

- One function, one codebase. The CrossHair result may not hold for code
  without regexes.
- The VerusEval and EvilGenie abstracts were fetched from the arXiv
  API and match what is cited. SpecBench and the agentic PBT paper were
  read from search snippets only and are not cited.
- tome recorded the four retrieval channels as uncontrolled. Each agent
  reported a passing canary in free text, which `parse_envelope` could
  not read. Fixed in bbec82b76: the workflow now returns parse-ready
  envelopes.
