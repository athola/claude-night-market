# Change Lenses

Five defect classes that reviewers caught on agent-written changes after
the author's own review passed them. Reader: a session running Step 3
on a diff.

A lens runs only when its trigger matches the diff. A finding without
its evidence is not posted: the evidence is what lets the author check
it in one read, and a reviewer asked to find more bugs finds more false
ones with them. Finding nothing is a valid outcome. Post findings in the
shape `Skill(sanctum:pr-review-playbook)` module
`suggestion-comments.md` sets out.

## State combinations

Trigger: the change branches on two or more state values that vary
independently: optional fields, enum variants, flags, rows that may or
may not exist.

Write the case table, one row per combination the code can reach, and
the branch that handles each. The finding is a row no branch handles,
or one handled by falling through to a branch written for another row.
Evidence: the row.

## Event order

Trigger: callbacks, timers, retries, async tasks, locks, startup or
shutdown sequences, or a reconnect path.

Take two events that touch the same state and walk both orders, and the
case where one arrives while the other is in progress. The finding is
an order that leaves state wrong: a count spent before the work it
counts starts, a watcher registered after the event it waits for, a
flag cleared by a replay of old events. Evidence: the two events, in the
order that breaks.

## Nondeterministic choice

Trigger: code picks one item from several: the first row of a query,
the first match in a map or set, the head of an unordered list.

The finding is a choice whose result reaches an output or a stored
value without an order that makes it stable: a query without
`ORDER BY`, iteration over a hash map. Evidence: the query or loop, and
what differs between two runs.

## Contract collapse and unchecked claims

Trigger: a function returns a boolean, an empty value or a single error
type across several outcomes, or the change adds log, UI or doc text.

The finding is two outcomes a caller must treat differently that reach
it as one value: not found and failed both as `false`, invalid input
ignored where it should be refused. Text belongs here too: a log line
or a UI message that states a state the code did not check ("the
service is running" printed without asking the service). Evidence:
the outcomes and where they merge, or the claim and the missing check.

## Pinned dependency behavior

Trigger: the change relies on what a dependency does, beyond its type
signature: when it emits an event, what it retries, where it writes.

Read the dependency at the revision the lockfile pins, from the vendor
directory or the package cache, not from memory or its latest docs.
The finding is behavior the change assumes and the pinned source does
not have. Evidence: the file and line at that revision.
