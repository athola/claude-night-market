# Signals the Miner Emits

`self_improve.py mine` reads the transcript once and emits typed signals.
Weights follow `Skill(abstract:friction-detector)`: high 3, medium 2,
low 1. Each signal carries `evidence.line`, the transcript line it came
from. Open that line before acting on it.

| Kind | Weight | Raised when | Usual root cause |
|------|--------|-------------|------------------|
| `hook_block` | 3 | A hook rejected a tool call | The session did not know a rule the hook enforces |
| `denial` | 3 | A person or classifier rejected a tool call | The action was unexpected for the task |
| `interrupted` | 3 | A person stopped a turn or a tool | Wrong direction, or too slow to report |
| `retry_loop` | 3 | One command head failed 3 or more times | Guessing at a fix instead of reading the failure |
| `stop_hook_error` | 2 | A Stop hook errored | A gate the session could not satisfy |
| `tool_error` | 2 | A non-Bash tool returned an error | Wrong input shape or a stale assumption |
| `edit_miss` | 2 | Edit could not find its target text | Editing from memory after the file changed |
| `bash_failure` | 2 | A command exited non-zero, fewer than 3 times | Varies. Read the last line in `detail` |
| `compaction` | 2 | The context was compacted | Large reads or tool output early in the session |
| `reread` | 1 | One file was read 3 or more times | Lost context, or a file too large to hold |
| `large_output` | 1 | One tool result exceeded 20,000 characters | An unfiltered command or a whole-file read |

Exit code 1 from `rg`, `grep`, `diff`, `cmp` and `test` means "no match"
or "differs" and raises nothing.

## Fingerprints

A fingerprint is the kind plus a normalized description, with paths, hex
and numbers replaced by placeholders. Two occurrences of one problem in
different sessions share a fingerprint, which is what lets `dream`
count recurrence and lets the ledger judge a change.

## What the miner does not see

- Subagent and workflow transcripts, which are separate files. The digest
  lists the dispatches under `subagents`, not their contents.
- Whether a passing test was the right test. `outcomes` counts runs and
  results only.
- Intent. A person's correction appears in `prompts`, and only a reader
  can tell a correction from a new request.

The lenses exist for the last two. The miner supplies the lines, and
judgment stays with the reader.
