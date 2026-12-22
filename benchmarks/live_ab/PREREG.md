# Preregistration: does the scaffolding cut cost Claude Code anything?

The claim under test is narrow. Removing the process scaffolding on branch
`refactor/cut-process-scaffolding` does not lower the rate at which Claude
Code resolves real repository issues by more than a stated margin.
Everything below was fixed before any run, and a change after the first
run is recorded in `DEVIATIONS.md` with its date and reason.

Reader: a practitioner who wants to rerun this or to judge its result.

## Why this design

Olson's benchmark (`benchmarks/superpowers_replication/`) found one model
dropping 10.7 points with Superpowers installed, a 95% interval of -19.0
to -3.4, and no significant result for the other two. Recomputed from his
published scores, 12% to 18% of issue pairs changed outcome between two
draws of the same arm, and a 5-point effect needs 245 to 508 issues at 80%
power. A small single-draw run cannot tell a cut that did no harm from
one that did. This design is sized for that.

## Arms

| Arm | Plugins installed | Source |
|-----|-------------------|--------|
| A, cut | this marketplace at the branch head | commit recorded per run |
| B, pre-cut | this marketplace at v1.10.6 | `43ac7a87f` |
| C, none | no plugins | |

All arms run the same model ID, the same pinned Claude Code version, and
the same default sampling settings. The model ID and CLI version are
written into every result row, and a run whose recorded values differ
from the arm's pin is excluded and rerun.

## Tasks

- Primary set: SWE-bench-Live, at the dataset revision recorded in
  `tasks.lock`, graded by its prebuilt per-instance images and the
  `swebench` evaluation harness.
- The pilot is 60 instances drawn with seed 20261214 from that revision.
  The main run draws a disjoint sample with seed 20261215.
- Pilot tasks are never pooled into the main analysis.

## Draws and outcome

- K = 3 independent draws per task per arm. A task's score is the mean of
  its three resolved flags. Miller (arXiv 2411.00640) shows the variance
  term this removes, and Bjarnason (arXiv 2602.07150) measures 0.7 to 1.8
  points of single-run spread even at temperature 0.
- Resolved means the harness reports the instance resolved.
- An infrastructure failure before the agent's first turn (image pull,
  container start) is retried up to twice and then excluded for all arms
  of that task. An agent timeout, crash, or empty patch counts as
  unresolved. A sensitivity analysis repeats the primary test with those
  rows excluded.

## Hypotheses and tests

1. **Primary, non-inferiority, A against B.** A is non-inferior when the
   lower bound of the two-sided 90% interval for the paired mean
   difference (A minus B) is above minus the margin. The interval is the
   repository-clustered paired bootstrap from
   `benchmarks/superpowers_replication/analyze.py` with `level=0.90`,
   10,000 resamples, seed 147.
2. **Secondary, A against C.** Two-sided 95% interval with the same
   bootstrap.
3. Holm correction across hypotheses 1 and 2.
4. Checks: exact McNemar on the per-task majority vote, and a
   mixed-effects logistic model over all draws with task and repository
   random effects. A check that disagrees with the primary in sign is
   reported beside it, and the primary stays the reported result.
5. Cost, wall time, and output tokens per task are reported per arm with
   medians and the clustered interval, as descriptive figures only.

A non-significant difference is never reported as "no harm". Only
hypothesis 1 can support that sentence.

## Margin and sample size

The margin is 3 points if the main run can afford it, and 5 points if it
cannot. The pilot decides which, by this rule and no other:

- From the pilot, measure the discordance rate d between A and B on the
  per-task majority vote.
- The required count is n = (1.645 + 0.842)^2 * d / margin^2, rounded up.
- At d = 0.20 that is 1,375 tasks for 3 points and 495 for 5. At d = 0.10
  it is 688 and 248.
- If the 3-point count fits the budget below, the margin is 3. Otherwise
  it is 5, and that choice is committed to `DEVIATIONS.md` before any
  main-run task starts.

## Budget

The pilot is 60 tasks, 3 arms, and 3 draws: 540 runs. A published floor is
$0.67 per SWE-bench Verified task for Claude Code (Vals.ai), which puts the
pilot near $360. A 3-task smoke run first measures real cost per run, and
its figure replaces that estimate in this file before the pilot starts.
The main run is a separate decision taken on the pilot's numbers.

## What each result row records

Task ID, arm, draw, model ID, CLI version, plugin commit, harness commit,
image digest, resolved flag, wall seconds, input and output tokens, cost,
and exit reason.

## Not tested here

Per-skill attribution. SWE-Skills-Bench (arXiv 2603.15401) found 92 of 98
skills with no significant effect and single skills from +17.7 to -17.0
points, so blanket on-off arms can hide opposing effects. Knockout arms
for the skill families that survive this cut are follow-up work.
