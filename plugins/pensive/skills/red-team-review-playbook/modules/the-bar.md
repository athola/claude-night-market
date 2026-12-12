# The Bar

Which findings enter a red-team report, how each is labeled, and how
each is rated. Reader: a session at steps 3 to 6 of the red-team review.

## Admission

A finding enters the report only when it passes all five checks.

1. **Reachable.** Normal operation reaches the case, or one step outside
   normal operation does. One step outside means a missing file, an
   empty list, a zero the field allows, or a peer that drops mid-call.
   A crashed process, a corrupted database, or a setup nobody runs does
   not count.
2. **Has a failing input.** Name the input or the sequence of events
   that triggers it. A concern with no failing input goes under `Ask:`.
3. **Has evidence.** Give a `file:line` with its verbatim line text, or
   a command with its output.
4. **Is not style.** Formatting, naming taste, and lint rules belong to
   the linter. Leave them out.
5. **Survived a disproof attempt.** Step 6 looks for the guard, the
   caller check, or the test that makes the finding wrong.

## Findings About the Change Itself

These four come from the shape of the change, not from its code paths.
These four skip checks 1 and 2. Their evidence is the diff or the
description: the file list, the commit list, or the absent test.

- **Two jobs.** The change does a second job. Name it as a split, the
  first callout.
- **No test.** No new test, and no existing test the change makes pass,
  shows the changed behavior.
- **Not the smallest diff.** The diff carries a commit from another
  request, or edits that its step does not need.
- **Description gap.** The description does not name the work item, the
  step, the existing behavior, and the updated behavior.

## Excluded Unless Shown

Anthropic's `claude-code-security-review` action drops these classes in
its false-positive filter. Keep one only when the finding shows that
normal operation reaches it and names the harm.

- Denial of service, and memory or CPU exhaustion
- Missing rate limits
- Input validation with no shown impact
- Open redirects

An unbounded retry on a failure that happens every day is reachable. It
stays. An unbounded loop that needs a hand-built 4 GB request does not.

## Certain and Suspicious

Label every finding with one of these.

- **certain**: reproduced with a command, or traced from a reachable
  input to `file:line`.
- **suspicious**: needs a runtime check. Write `Settles by:` and the
  one check that would make it certain or drop it.

A second read by the model that made the finding does not make it
certain. The two reads share the same blind spots. Only a different
means does: a test run, a type check, a build, or a traced path.

The label is about certainty. The severity below is about harm. Keep the
two apart: a certain LOW and a suspicious HIGH are both valid.

## Severity

| Severity | Meaning |
|----------|---------|
| **CRITICAL** | Data loss, credential exposure, arbitrary code execution, or irreversible breakage of existing function |
| **HIGH** | A security hole reachable from user or model input, or breakage of a primary user flow |
| **MEDIUM** | A bug likely in normal use, or a significant behavior change the description does not state |
| **LOW** | A hardening gap, an edge case, or a documentation gap |

Rate on two things and state both: the worst credible outcome if the
defect fires, and whether normal input reaches it. A sink that could
be SQL injection is not CRITICAL until untrusted input reaches it.

CVSS bands rate a published vulnerability, not a diff. Use this scale
for change review.

## Why the Bar Is Strict

A review comment that turns out wrong costs more than the minutes spent
dismissing it. Practitioner reports describe each dismissed comment
lowering attention to the next one, so a real catch gets skimmed. One
team's tally of 173 bot comments found 4 valid bug catches and 142
style remarks.

Model judgment alone is a weak filter for security. One study measured
54.5% balanced accuracy for current models on vulnerability detection,
and better prompts did not close the gap. Industrial review systems
answer with a second pass that checks each finding before anyone sees
it. ByteDance's BitsAI-CR reports 75% precision from a rule checker
followed by a review filter. The admission checks and step 6 are that
second pass.

Sources:

- [claude-code-security-review](https://github.com/anthropics/claude-code-security-review)
- [I let AI handle my PR reviews for 30 days](https://dev.to/hopkins_jesse_cdb68cfa22c/i-let-ai-handle-my-pr-reviews-for-30-days-the-data-was-ugly-1odd)
- [Alert fatigue comes for code review](https://dev.to/pyor/alert-fatigue-comes-for-code-review-16kj)
- [To Err is Machine](https://arxiv.org/abs/2403.17218)
- [BitsAI-CR](https://arxiv.org/abs/2501.15134)
