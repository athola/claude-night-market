# Report Shape

How to write the red-team report. Reader: a session at step 7, and the
person who reads the report before a merge.

## Writing Rules

These rules apply to every sentence in the report.

1. Define each code name the first time it appears. Say what it is in
   plain words, for example "`DownloadManager` (the class that runs
   downloads and reports their progress)".
2. Explain a thing first. Then give its steps in order.
3. Write one idea per sentence.
4. Use the same words for the same thing every time.
5. Do not hedge with "might" or "seems". Use the `certain` and
   `suspicious` labels instead.
6. Give numbers instead of adjectives: "2 callers", not "several".

## The Finding Shape

A finding is a review note of two sentences: the rule, then the bound.

- **The rule** states what must hold, as a general statement a reader
  can check against any code.
- **The bound** states where this change breaks the rule. It names the
  input that triggers it and gives the evidence.

Put the severity word and the label before the two sentences:

```markdown
- HIGH (certain). A retry must resume from the bytes already on disk.
  `Downloader.kt:212` sets `received = 0` before each attempt, so a
  download dropped at 90% restarts from zero.
- MEDIUM (suspicious). A path built from a model name must stay inside
  the models directory. `ModelStore.kt:88` joins the name with no `..`
  check. Settles by: does any caller pass a name it did not validate?
```

## Section 1: Executive Overview

Write `## Executive Overview` with four lines. Use no code name that the
line does not define.

- **Before:** One or two sentences on what happened before the change,
  and why that was a problem.
- **After:** One or two sentences on what the change does, and whether
  it fixes the problem.
- **Impact:** One or two sentences on who is affected, what breaks if
  the change is wrong, and whether it can be reverted.
- **Callouts:** One short line per finding, with its severity and what
  to fix. Put a split first. Then put the highest severity first. When
  there are more than 3 LOW findings, write them as one line with their
  count. Write `None` when there are no findings.

## Section 2: Details

Write `## Details` with these parts, in this order.

1. **Target.** Write one `Target:` line: the target, its base, the
   files changed, and the added and removed line counts.
2. **Terms.** Define each code name the Details section uses.
3. **How it works.** Give numbered steps for what the change does.
4. **Surface and blast radius.** Write `Surface map:` with one line per
   changed file: the file, its callers, and the shared state it touches.
   Then say what breaks if the change is wrong, and how to revert it.
5. **Existing and Updated.** Write `Existing:` and `Updated:` lines that
   describe the same behavior in the same words. The only difference a
   reader sees is the change.
6. **Findings.** Write one bullet per finding in the finding shape.
   Leave out each case the bar excludes. Do not add a findings table.
   Then write `Skipped checks:` with the security checks you skipped, or
   `None`.
7. **Closing lines.** Write these three lines:
   - `Split:` the second job to split out, or `None`.
   - `Ask:` the questions the code cannot answer, or `None`.
   - `Test:` the test that shows the change works, or the test that is
     missing.

## Template

```markdown
## Executive Overview

- **Before:** ...
- **After:** ...
- **Impact:** ...
- **Callouts:** None

## Details

Target: !207 into main, 10 files, +324 -133

Terms: ...

How it works:

1. ...

Surface map:

- `path/File.kt`: called by ...; touches ...

Blast radius: ...

Existing: ...
Updated: ...

Findings:

- None

Skipped checks: None

Split: None
Ask: None
Test: ...
```
