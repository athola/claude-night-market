# Addressing Suggestions

How to decide on each review suggestion, and how to land it, when the
merge request is one of a moving set. Each rule here answers a failure
seen while addressing threads on stacked, agent-reviewed merge requests.
Read it in Step 2 (the decision) and Step 4 (the landing).

## Before Deciding

- **Read the merge request's state first.** A merged or closed merge
  request has no branch to push to. Put each fix on a follow-up branch
  from the target, open a new merge request for it, and reply on the
  thread with its link.
- **Fetch the remote head.** If someone else already pushed the same
  fix, or a later merge request made the thread moot, drop yours and
  reply with the commit that covers it. When two resolutions of the same
  merge exist, compare them (`git range-diff`, or `git show
  --remerge-diff` on each merge). Keep the one already pushed unless
  yours fixes something it misses.
- **Look for overlapping suggestions.** Two threads can propose different
  fixes for one defect, from two reviewers or two sessions on one
  account. Pick one on its merits: which is verified against the current
  head, and which covers more. Apply that one and resolve the other with
  a pointer to it ("Superseded by <thread>, applied in <commit>").

## Deciding on a Guard

A suggestion that adds a check is a claim that a state is reachable.

- Apply a guard at a boundary. A value read from another process,
  runtime or library is a boundary: JSON from a service, a file a user
  edits, a platform API. It is a boundary even when the current producer
  never sends the bad value, because the code cannot control the next
  producer.
- Decline a guard on an internal state no caller can produce. Name the
  callers in the reply.
- When a suggestion both removes a silent default and adds handling,
  removing a guess wins over adding a branch. Replacing a default that
  guesses (`?: "QUIC"`, `= 0`, `unwrap_or_default()`) with an explicit
  "unknown" outcome is applied even when the state is rare. A new branch
  for that state is still declined when nothing reaches it.
- Record the decision in the thread: applied with the test name, or
  declined with the reason. A resolved thread with no reply leaves the
  next reader to guess.

A finding that says code is redundant is a claim about the tests. Delete
the code and run the tests before agreeing. If a test fails, reply with
it and keep the code.

## Landing a Suggestion

- A suggestion applied with the platform's Apply button arrives as a
  commit with a generic message and no test. Follow it with a commit
  that adds a test that fails without it and passes with it. Name that
  test in the thread reply.
- A suggestion applied by hand gets the same test, written first.
- The fix must clear the symptom the thread describes, not just change
  the line it anchors to. Run the test that shows the symptom.

## A Moved Stack Head

Another author may be merging the stack's branches into each other while
you work. Fetch before each push. When the remote head is not an
ancestor of your local branch, cherry-pick your commits onto the remote
head, run the tests again, and push fast-forward only. Do not
force-push a branch another author is cascading. After the push, name
the dependent merge requests that still need the fix, so whoever runs
the cascade carries it down.

## A Failing Pipeline After the Push

Decide whether a red test is a flake or a regression before changing
anything.

- Read the failure. A timeout in a test that waits on real time is a
  flake candidate. A changed assertion value is not.
- Check whether the commit touches the failing test's code path.
- Run the test locally several times on the same commit. Retry the CI
  job once.

Call it a flake only when the same commit both fails and passes, or the
test fails on the target branch without the change, and the commit does
not touch the path. One green rerun is not evidence by itself: report
the runs that flipped. Otherwise treat it as a regression and fix it with
a failing test first.

## Exit Criteria

- [ ] Each thread has a reply: applied with a commit and test, declined
  with a reason, or superseded with a pointer.
- [ ] Every suggestion applied through the UI has a following test
  commit.
- [ ] Pushes to a shared stack branch were fast-forward only.
- [ ] A failing pipeline was classified with the runs that support it.
