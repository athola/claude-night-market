---
name: pr-prep
description: Prepares pull requests by running quality gates, drafting descriptions, and validating tests. Use when completing a feature and ready for review.
alwaysApply: false
category: artifact-generation
tags:
- git
- pr
- pull-request
- quality-gates
- testing
tools: []
complexity: medium
estimated_tokens: 1000
progressive_loading: true
modules:
- quality-gates.md
- pr-template.md
dependencies:
- sanctum:git-workspace-review
- imbue:proof-of-work
- imbue:justify-playbook
- imbue:structured-output
- scribe:slop-detector
- scribe:doc-generator
---
# Pull Request Preparation Workflow

## When NOT To Use

- Reviewing someone else's PR (use `sanctum:pr-review`)
- Only the commit message is needed (use `sanctum:commit-messages`)

## Usage

Use this skill to stage changes and generate a PR summary. Run `Skill(sanctum:git-workspace-review)` first to capture the repository state and diffs.

## Required Progress Tracking

Create progress items for these steps before starting:
1. `pr-prep:workspace-reviewed`
2. `pr-prep:quality-gates`
3. `pr-prep:self-reviewed`
4. `pr-prep:changes-summarized`
5. `pr-prep:testing-documented`
6. `pr-prep:pr-drafted`
7. `pr-prep:content-verified`

Mark each item as complete as the section is finished.

## Step 1: Review Workspace (`workspace-reviewed`)

Confirm that `Skill(sanctum:git-workspace-review)` is complete. If changes were staged after the initial review, re-execute the skill to refresh the context.

## Step 2: Run Quality Gates (`quality-gates`)

Execute formatting, linting, and tests using project-specific commands
(e.g., `make lint`, `make test`). Resolve all failures before
proceeding. If a task cannot be executed locally, document the reason
and the alternative validation performed. Language-specific commands
and failure handling are detailed in `modules/quality-gates.md`.

### Capabilities Reference Sync

If any plugin files changed (plugin.json, skills, commands,
agents, or hooks), run `make docs-sync-check` to verify
`book/src/reference/capabilities-reference.md` is current.
If it reports discrepancies, run `/sync-capabilities --fix`
or update the reference manually before proceeding.

## Step 2.5: Self-Review Pass (`self-reviewed`)

Read the diff as if you are a reviewer seeing it for the
first time. This catches scope creep, stale debug code,
and unclear changes before anyone else spends time on
them.

**Automated checks:**

```bash
# Check for debug statements left in
git diff --cached --name-only | xargs grep -nE \
  '(console\.log|print\(|debugger|TODO|FIXME|HACK|XXX)' \
  2>/dev/null || true

# Check for commented-out code blocks (3+ consecutive lines)
git diff --cached | grep -c '^+.*//.*[a-zA-Z]' || true

# Check for formatting-only commits mixed with feature work
base="$(git symbolic-ref --short refs/remotes/origin/HEAD)"
git log --oneline "$(git merge-base HEAD "$base")"..HEAD | \
  grep -iE '(fmt|format|lint|style|whitespace)' || true
```

**Machine review:**

Run a machine review of the diff before the PR opens. The human
reviewer then spends their time on what a machine cannot judge. Use
`Skill(pensive:unified-review-playbook)` for a change that spans several
dimensions, or `/code-review` for a smaller one. Fix or answer each
finding before posting.

Then run the three checks reviewers kept finding missed on agent-written
changes. They are the author's to run, and a model's review of its own
work is not a substitute: in a code-modernization study, models
endorsed 31.7% of their own behavior-changing outputs as preserving
behavior ([arXiv 2605.21537](https://arxiv.org/abs/2605.21537)):

- The change lenses in `Skill(pensive:bug-review-playbook)` whose
  triggers the diff matches.
- Every added or modified test against the merge base, then each
  behavior-changing hunk reverted alone:
  `Skill(sanctum:validate-pr-playbook)` Step 3.
- A search outside the diff for comments and docs that name what the
  diff renamed, removed or changed:
  `Skill(sanctum:pr-review-playbook)` module `review-questions.md`, Q4.

**Additive bias audit:**

Run `Skill(imbue:justify-playbook)` to compute the additive bias
score and check Iron Law compliance. If the score is
YELLOW or above, justify each flagged signal before
proceeding. If RED or STOP, rethink the approach.

**Manual verification:**

- [ ] Read the full diff: does every change serve the
      stated goal?
- [ ] No debug statements or `TODO` markers left in
- [ ] No commented-out code blocks
- [ ] No formatting changes mixed with logic changes
- [ ] No fixup commits that should be squashed
- [ ] Additive bias score is GREEN or justified YELLOW
- [ ] Each machine-review finding is fixed or answered
- [ ] Iron Law compliance: PASS (no test tampering)

If issues are found, fix them before proceeding.

## Step 3: Summarize Changes (`changes-summarized`)

Start from the analyzer rather than from a fresh reading of the diff:

```bash
base="$(git symbolic-ref --short refs/remotes/origin/HEAD)"
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/pr_prep_analyze.py" --base "${base}"
```

If `CLAUDE_PLUGIN_ROOT` is unset (Cursor sets `CURSOR_PLUGIN_ROOT`), the
plugin root is the directory above this skill's `skills/` folder.

The base is the remote's default branch, because a repository may use
`master`, `main` or another name. When `origin/HEAD` is not set, the
first command fails. Run `git remote set-head origin --auto` once, or
set `base` to the branch the PR targets.

It reads the branch's changed files and commits, sorts the files into
feature, test, docs and other, flags any `!` breaking-change marker in
a commit subject, reports the quality gates it can decide from the
changed-file list (tests touched, docs touched, changes described),
recommends a merge strategy, and prints a description scaffold. Pass
`--reviewer-map <json>` to map path prefixes to reviewers, or `--json`
to consume it as data.

A gate printed `unknown` (`null` in JSON) means the script evaluated
nothing: it runs no test, lint or type check and makes no release
decision, so `passes_checks` and `includes_breaking_changes` always
read `unknown`. Treat `unknown` as "you must check this yourself",
never as a pass. Step 2 is where `passes_checks` gets its answer.

Before drafting, check whether the change is design-bearing: it adds a
component, a public contract, a data model, a dependency, or a
cross-team behavior. A design-bearing change with no decision record (an
issue with an agreed approach, an ADR, a design doc or a plan) should
say so to the user now. Agreeing the approach before review is cheaper
than redesigning in it. Routine changes need no record. Detail:
`Skill(sanctum:pr-review-playbook)` module `review-questions.md`.

Then use the notes from the workspace review and the analyzer's
categories to identify the key points in the diffs, and group them
into 2-4 paragraphs on the technical changes and their rationale. Note breaking
changes, migrations, or documentation updates.

## Step 4: Document Testing (`testing-documented`)

List each test command executed and its result. If tests were skipped,
document the reason and the mitigation plan.

Attach a manual test plan when any of these hold:

- The change has no automated coverage.
- It touches a user-facing or CLI-facing flow.
- It is a bug fix. Give reproduce, fix, and verify steps, where the
  reproduce step fails on the parent commit.
- It changes an external contract.

Write it as numbered steps, each stating its expected result. A step
without an expected result is a step the reviewer cannot fail. Format
and examples are in `modules/pr-template.md`.

## Step 5: Draft the PR (`pr-drafted`)

Project template first: when the project's merged, human-edited
descriptions share a shape, write that shape and apply the rules in
the "Project template first" section of `modules/pr-template.md`.
Otherwise populate the default.

Before posting, check that every file the description names is in the
diff. A description claiming changes the diff lacks merges far less
often (arXiv 2601.04886):

```bash
base="$(git symbolic-ref --short refs/remotes/origin/HEAD)"
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/description_paths.py" --base "${base}" pr_description.md
```

It exits 1 on a named file that does not exist or on a scaffold comment
left unfilled, and 2 when git cannot resolve the base.

Find who should review the parts of the change outside the author's
lane. The script reads each touched directory's history up to the
base, honors CODEOWNERS first, and prints names for the Who row:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/review_routing.py" --base "${base}"
```

Populate the template with the facts table (Who, Where, When), then
the Why and What-and-how sections, then Test plan and Checklist. Write
the title imperative and self-contained so it reads correctly in `git
log` out of context.

All three table rows are filled on every PR. A row that does not apply
says so (`External: none`, `on merge`) rather than being deleted, so a
reader can tell an omitted blast radius from a blast radius of none.

Add issue references, screenshots, migration guides, or follow-up
items as the change calls for them. Template structure, worked
examples, and size variations are in `modules/pr-template.md`. The
decision behind the structure, with its sources, is recorded in
`docs/adr/0021-pr-descriptions-in-two-registers.md`.

## Step 6: Verify Content Quality (`content-verified`)

Apply `Skill(scribe:slop-detector)` principles to the draft. Verify that the PR description avoids tier-1 slop words (delve, comprehensive, leverage, utilize, robust, seamless) and formulaic phrases like "I'd be happy to" or "It should be noted." Ensure there is no AI attribution in the text and that all claims are grounded with evidence such as commands, numbers, or filenames. Use active voice and maintain a balanced structure with prose for context.

### Vocabulary Substitutions

- Replace **leverage** or **utilize** with **use**.
- Replace **comprehensive** with **thorough** or **complete**.
- Replace **robust** with **solid** or **reliable**.
- Replace **facilitate** with **help** or **enable**.
- Replace **streamline** with **simplify**.

### Remediation

If the description contains slop, apply `Skill(scribe:doc-generator)` principles to ground claims with specifics, remove marketing language, and use direct statements.

## Output Instructions

Write the final PR description to the specified path, then display the file path and its contents for confirmation.

## Notes

Do not include tool or AI attribution in the PR text. If changes are
required mid-process, re-run quality gates. This skill covers
preparation. Pushing changes and opening the PR happen outside it.

## Supporting Modules

- [Progress item patterns](modules/todowrite-patterns.md) - naming conventions
  for sanctum progress items

## Troubleshooting

If project-specific commands like `make` or `npm` are unavailable, verify the environment setup against the `README`. For permission errors, check write access to build directories. If a step fails without clear output, retry the command with verbose flags to inspect the logs.

## Exit Criteria

- [ ] All 7 progress items (`pr-prep:workspace-reviewed` through
      `pr-prep:content-verified`) are marked complete before the
      skill declares done
- [ ] Quality gates (formatting, linting, tests) run and pass; any
      failure is fixed before proceeding, not skipped
- [ ] Every gate the analyzer printed as `unknown` has been decided by
      hand, because `unknown` means nothing evaluated it: the script
      runs no test, lint or type check, so `passes_checks` and
      `includes_breaking_changes` always arrive that way
- [ ] PR description file written to the specified path and its
      contents displayed for confirmation
- [ ] Facts table present with all three rows (Who, Where, When)
      filled, including the `External:` half of Where, or the
      project's own shape used instead (Project template first)
- [ ] `review_routing.py` ran, and each directory it reports as
      outside the author's lane names its suggested reviewer in the
      Who row, or the description says why none is needed
- [ ] `description_paths.py` ran on the description file. Each
      `phantom` line is fixed, or is a device or build path outside
      git. Each `not in diff` line names a file the description means
      to mention unchanged
- [ ] Why section grounded in an issue, a number, or an incident
      rather than a general claim
- [ ] Manual test plan attached whenever one of the four triggers in
      Step 4 fires, with an expected result on every step
- [ ] Additive bias score from `imbue:justify` is GREEN, or YELLOW
      with each flagged signal explicitly justified
- [ ] No added or modified test passes on the merge base in a
      behavior-changing commit, and no comment or doc outside the diff
      still names behavior the diff removed
- [ ] PR description contains none of the tier-1 slop words (delve,
      comprehensive, leverage, robust, seamless, etc.)
