# Pre-Post Checks

What to confirm between writing a finding and posting it, and after
posting it. Each check here answers a failure seen on real reviews of
stacked, agent-written merge requests. Some examples: a suggestion that
called a helper the codebase did not have; a posted fix that left the
symptom in place; a claim checked against a target branch that had moved
that morning; suggestions posted minutes after their merge request
merged; and two sessions on one account posting rival fixes for the same
line. Reader: a session about to post `/pr-review` findings.

## The Target, Not the Base

The diff is computed against the merge base, but the change lands on the
tip of the target branch. Check each claim at the tip of the target
branch before posting it. A file, symbol or constant a finding names is
looked up there, not in the merge request's own checkout. When the
target has moved since the merge request was opened, a claim that was
true at its base can already be false. Record the commit each finding
was checked at in the local report. A later pass then knows which
findings to check again after the target or a stack parent moves.

This does not replace the merge-base test runs in Phase 4. Those ask
whether a test guards the change, and the base is the right place to
ask. This check asks whether a statement is still true where the change
will land.

## Prove the Suggestion

A suggestion block asserts the exact fix. Before posting one, apply each
suggestion in a worktree at the merge request's head, build it, and run
the test that shows the symptom. The test must fail without the
suggestion and pass with it. A suggestion that calls a name the code does
not define fails at the build. A suggestion that compiles but leaves the
symptom fails at the test: for example, a stale label that a refresh
should clear, where the refresh never runs. When the check cannot be
run, post it as prose that names the defect and the proposed direction,
not as a suggestion block.

A finding that says code is redundant makes a claim about the tests.
Delete the code, run the suite, and post the result with the finding.

## Siblings in a Stack

A merge request that is one of several open against the same target can
pass its own pipeline and still break the set. Two changes can merge
cleanly as text and then fail to compile together, or the later one can
quietly undo the earlier one's fix. Before posting on one member of a
set, trial-merge it with the open merge requests it will land beside,
build the result, and run the affected tests. Report a conflict or a
break as a finding on the later merge request, naming the other one.

## Documentation and Agent Rules Are Claims

A changed README, ADR, docstring, `AGENTS.md`, `CLAUDE.md` or editor
rule file makes claims about code: a function exists, a constant has a
value, a flag is accepted. Check each named symbol, path and number with
a grep at the target tip, and post only what the grep contradicts, with
the grep as the evidence. The deterministic check comes first. An LLM
reading the prose against the code adds noise unless a grep or a test
backs each claim it flags.

The merge request description is checked the same way: "stacked on"
lines, test counts, "merges cleanly", and "refactor" on a change that
alters behavior.

## Say What Was Run

A reasoned trace and an executed command read the same in a report
unless the report says which is which. Label each check static or run.
A run check carries its command and exit status. Output filtered through
`grep` or `tail`, with no exit status, counts as static.

## The Script Statuses

`plugins/sanctum/scripts/post_formal_review.py` refuses three states
before it posts anything:

| Exit | Status | What to do |
|------|--------|------------|
| 3 | `pending-draft` | Review your own unsent draft, then `--pending join` or discard it |
| 4 | `not-open` | The merge request merged or closed. Put each fix on a follow-up branch from the target and say so in the report |
| 5 | `overlap` | A finding lands on a line with an unresolved thread. Read it: drop a duplicate, reply on that thread, or rerun with `--overlap post` when the finding is distinct |

Exit 4 and exit 5 apply to hand-posted suggestions too. Before each
manual post, read the merge request's `state` and its discussions.

## After Posting

On GitLab, read back each posted suggestion note. Its `suggestions`
list must hold one entry with `appliable` true. A 200 response with an
empty list means the block did not anchor, and the author sees a plain
comment with a code fence. Notes can also vanish after posting, deleted
by another user or another session. Re-read each thread before reporting
it posted. A 404 is reported as deleted, not as posted.

## Exit Criteria

- [ ] Each posted claim was checked at the target tip, and the report
  records the commit.
- [ ] Each suggestion block was applied, built and tested, or was posted
  as prose instead.
- [ ] A member of a stacked set was trial-merged with its siblings.
- [ ] Each check in the report is labeled static or run.
- [ ] Posted suggestions read back as appliable, and every thread the
  report lists still exists.
