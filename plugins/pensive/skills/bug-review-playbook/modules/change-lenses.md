# Change Lenses

Seven defect classes that reviewers caught on agent-written changes after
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
flag cleared by a replay of old events. Two shapes recur in networked
code. In the first, a late event re-inserts state after a disconnect or
teardown removed it. In the second, a state machine changes only on a
periodic tick, so a transition that starts and ends between two ticks is
never seen. Evidence: the two events, in the order that breaks.

## Nondeterministic choice

Trigger: code picks one item from several: the first row of a query,
the first match in a map or set, the head of an unordered list.

The finding is a choice whose result reaches an output or a stored
value without an order that makes it stable: a query without
`ORDER BY`, iteration over a hash map. Evidence: the query or loop, and
what differs between two runs. Eviction by `keys().next()` on a hash
map is this finding: it removes an arbitrary entry, not the oldest.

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
Check it on the runtime the code ships on, too. One library can behave
differently on the platform runtime than on the runtime the unit tests
use. A JSON library can return `""` for a null on one and `"null"` on
the other. A test that passes on the wrong runtime is no evidence. The
finding is behavior the change assumes and the pinned source does not
have. Evidence: the file and line at that revision, or the test run on
the shipping runtime.

## Silent defaults and fallbacks

Trigger: the change adds a default parameter value, a fallback
(`?:`, `??`, `||`, `unwrap_or`, `getOrElse`), an empty `catch`, or a
mapping from an unrecognized input to a known one.

The finding is a default or fallback that turns a missing, invalid or
unknown value into a plausible one, so a wrong call compiles or a bad
state reads as a normal one. Examples: a nullable parameter with a
default that lets a two-argument call skip a check; a database error
read as "no row"; an unknown scheme read as the common one. Ask for an
explicit choice: a required parameter, a refusal, or an "unknown" the
caller must handle. A fallback the change states as policy, for an
outage it means to survive, is not a finding. Evidence: the call or
input that reaches the default, and what the caller then sees.

## Sibling paths

Trigger: the change adds a bound, guard, filter or validation to one
path: one config key, one handler, one call site.

Search for the same rule on its siblings: the other keys parsed by the
same loader, the other handlers of the same message, the other callers
of the same function. The finding is a sibling that still lacks the
rule, where the same input reaches it. Evidence: the guarded path, the
unguarded sibling, and the input that reaches both.
