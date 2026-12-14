---
name: proof-enforcement
description: |
  How proof-of-work and the Iron Law are checked before a completion
  claim: which hooks run, what they look for, and the self-check a
  session applies where no hook can reach.

  The Iron Law: no implementation without a failing test first. A test
  written after the code tends to confirm the code ("Cargo Cult TDD")
  instead of driving the design.
triggers:
  - PreToolUse (tdd_bdd_gate)
  - SessionStart (branch measurement)
  - Stop (untested-edit reminder)
---

# Proof Enforcement

Claude Code cannot intercept an outgoing message, so no hook can block a
completion claim that lacks evidence. The checks below run at the points
a hook can reach. The rest is a self-check the session applies before
it writes "done".

## What Runs

| Event | Hook | What it does |
|-------|------|--------------|
| PreToolUse (Write/Edit) | `imbue/hooks/tdd_bdd_gate.py` | Before an implementation file is written, checks for its test file and injects a TDD/BDD reminder when none exists |
| SessionStart | `sanctum/hooks/post_implementation_policy.py` | Prints the branch measurement and a pointer to proof-of-work, only past 500 changed lines or with no test file touched |
| Stop | `sanctum/hooks/verify_workflow_complete.py` | One line when the turn edited code and ran no test after the last edit; never blocks |
| SessionStart | `imbue/hooks/session-start.sh` | Routes to `Skill(imbue:proof-of-work)` and names the Iron Law |
| On demand | `validators/iron_law.py --git-log`, fed `git log` for the branch | Reports any implementation file committed before its test (run by `/justify`) |
| On demand | `validators/proof_of_work.py` | Checks a report for `[E1]` references, a status line, and unsupported claim phrases |

## Self-Check Before a Completion Claim

### Signals that a message is a completion claim

- Direct: "done", "finished", "complete", "ready to use", "all set",
  "setup is complete", "implemented", "added".
- Implicit: "should work", "will work", "just restart", "this fixes",
  "you can now".
- Recommendations: "recommend", "suggest", "the best approach", "you
  should".

### What the claim carries

1. **Evidence.** `[E1]`, `[E2]` references to command output from this
   session, or a command block followed by its result.
2. **Tested commands.** Every command the message recommends was run,
   and its output, errors included, is shown.
3. **Known issues.** For a recommended approach: the version in use,
   issues found for it, and limitations. This one is advisory.
4. **TDD evidence.** For an implementation:
   - `proof:iron-law-red`: the failing test output, captured before the
     implementation.
   - `proof:iron-law-green`: the minimal implementation passing it.
   - `[E-TDD1]`, `[E-TDD2]`, `[E-TDD3]`: the RED, GREEN, and REFACTOR
     commits, or the `iron_law.py --git-log` verdict for the branch.
   - Coverage output for line, branch, and mutation gates.
5. **Acceptance criteria.** Each criterion is listed with the evidence
   for it and a PASS or FAIL, and the message ends with a status:
   COMPLETE, PARTIAL, or BLOCKED.

When TDD was not followed, the claim says so and uses the recovery in
`skills/proof-of-work/modules/iron-law-enforcement.md` (Recovery from
Violations): redo test-first, or retrofit the tests and record the
commits and the revert evidence.

```markdown
## Acceptance Criteria
- [ ] Criterion 1
- [ ] Criterion 2

## Test Evidence
- Criterion 1: [E1] PASS
- Criterion 2: [E2] FAIL

## Status
BLOCKED / PARTIAL / COMPLETE
```

### Messages that need none of this

1. Questions asking for clarification.
2. Explicit progress updates ("in progress: testing configuration").
3. Analysis that reports findings without claiming completion.
4. A user who asked for a best guess without validation. Say that it is
   unvalidated.

## Detection Logic

The same rules as code, for a hook or a review script that has the
message text. `validators/proof_of_work.py` checks the related
contract on a finished report: evidence count, status line, and
unsupported claim phrases.

```python
def requires_proof_of_work(message: str) -> bool:
    """Check if message requires proof-of-work validation."""

    # Completion signals
    completion_patterns = [
        r"\b(done|finished|complete|completed)\b",
        r"\bready to (use|go|test)\b",
        r"\b(setup|configuration|installation) is (done|complete)\b",
        r"\b(should|will|would) work\b",
        r"\bjust (restart|run|install|enable)\b",
        r"\b(implemented|built|created|added|fixed)\b",
        r"\byou can now\b",
        r"\ball set\b",
    ]

    has_completion_signal = any(
        re.search(pattern, message, re.IGNORECASE) for pattern in completion_patterns
    )

    if not has_completion_signal:
        return False  # No completion claim, no proof needed

    # Check for exemptions
    question_patterns = [r"\?$", r"^(what|how|why|when|where|which|can you)\b"]
    is_question = any(
        re.search(pattern, message, re.IGNORECASE | re.MULTILINE)
        for pattern in question_patterns
    )

    in_progress_patterns = [r"\bin progress\b", r"\bworking on\b", r"\bstill\b"]
    is_in_progress = any(
        re.search(pattern, message, re.IGNORECASE) for pattern in in_progress_patterns
    )

    if is_question or is_in_progress:
        return False  # Exempted

    # Check for evidence markers
    evidence_patterns = [
        r"\[E\d+\]",  # Evidence references
        r"```bash\n.*\n```.*\nResult:",  # Command with result
        r"(Result|Status):\s*(PASS|COMPLETE|FAIL|BLOCKED|PARTIAL)\b",  # Verdicts
        r"(Tested|Verified|Evidence):",  # Explicit markers
    ]

    has_evidence = any(
        re.search(pattern, message, re.IGNORECASE | re.DOTALL)
        for pattern in evidence_patterns
    )

    return not has_evidence  # A completion claim without evidence
```

## Example

A message drafted as:

> "I've configured LSP for you. The .cclsp.json file is set up correctly
> and cclsp is in your MCP config. Just restart Claude Code and the LSP
> tools will be available."

carries four completion signals ("configured", "set up correctly",
"just restart", "will be available") and no evidence. After running the
validation it reads:

> [E1] Testing cclsp startup:
>
> ```bash
> $ CCLSP_CONFIG_PATH=config.json npx cclsp@latest
> # Output shows language servers timeout
> ```
>
> Result: starts, but the servers do not initialize.
>
> [E2] Known issues: Issue #14803, LSP broken in Claude Code
> 2.0.69-2.0.76.
>
> Status: BLOCKED. Options: downgrade to 2.0.67, or wait for a fix.

## Related

- `scope-guard-integration.md`: feature evaluation before implementation
- `Skill(imbue:proof-of-work)`: the evidence format and validation steps
