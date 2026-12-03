---
description: Hard limits on file reads before implementation to prevent token waste
alwaysApply: true
---

**Cap discovery reads before implementing!**

When implementing features, fixes, or refactors, limit
how many files you read before starting to write code.
Reading "one more file for context" is the #1 cause of
token waste: 68 tool calls burning 50k tokens on a
single turn.

**Read budgets by task type:**

| Task | Max Reads | Then |
|------|-----------|------|
| Implement from spec/requirements | 8 files | Start writing |
| Bug fix (known location) | 5 files | Start fixing |
| Refactor (known scope) | 1 per file changed | Start refactoring |
| Open exploration | 15 files | Report findings |

**What counts toward the budget:**

- Each `Read` tool call = 1 read
- Each `Grep` with `output_mode: "content"` = 1 read
- `Grep` with `files_with_matches` = free (returns paths only)
- `Glob` = free (returns paths only)
- `Read` with `offset`/`limit` targeting <50 lines = 0.5 reads

On macOS, Linux and WSL the Grep and Glob tools are absent by default,
and searches run through Bash. The same prices apply there: `cat`,
`head`, `tail`, `nl` and content `rg`/`grep` = 1 read. `rg -l`,
`grep -c`, `find` and `ls` = free. `sed -n 'X,Yp'` under 50 lines =
0.5. imbue's `vow_bounded_reads.py` counts a Bash call only when every
step in it is discovery. `cat x && make test` is not counted.
A Bash edit resets the count where Claude Code records Bash diffs
(auto and bypass modes, or `bashEditDiffEnabled`). Elsewhere only Edit
and Write reset it.

**Read order (most valuable first):**

1. The spec, requirements, or issue being implemented
2. The file(s) you will modify
3. Imports/interfaces those files depend on
4. Stop. Start writing.

**If you think you need more context:**

- Ask the user. Do not read more files.
- Say: "I've read N files and have enough context to
  start. Should I read more, or proceed?"

**Override: user-only, explicit.**

These limits can ONLY be exceeded when the user
explicitly requests deeper exploration. Examples:

- "Read more files" / "explore the codebase"
- "Read the whole module" / "understand everything"
- "I want you to be thorough, read what you need"
- "ultrathink" / "explore deeply" / "deep dive"
- "take your time and understand the full context"

Nothing else lifts the budget. Wanting more context, one more file to
be safe, or the full picture is the situation the budget exists for:
those reads are the ones that burned the quota. A complex task gets
focused reads, not more of them. Where a name is used elsewhere is a
`Grep` for paths, which is free. Read the file only when the change
cannot be made without it. When the budget is spent and the task is
not clear, ask, with the count of files read.

**Why this rule exists:**

Users report 60%+ of their daily quota consumed in a
single turn due to unbounded discovery reads. The model
over-indexes on "read before writing" guidance and reads
30-60+ files for tasks requiring 3-5. This rule makes
the budget explicit and the override user-controlled.
