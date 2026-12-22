# The Ledger: How Each Run Grades the Last

A self-improvement loop that only adds things grows until its own
instructions are the problem. The ledger is what lets a run take changes
back out.

## Recording a change

After a proposal is committed:

```bash
python3 self_improve.py ledger record \
  --fingerprint "hook_block:write: blocked: inline lint suppression ..." \
  --change "skill-authoring: name the per-file-ignores route" \
  --prediction "no inline-suppression hook blocks in the next two sessions" \
  --ref <commit sha>
```

Every field is required, and a blank one is refused. A change that
predicts nothing cannot be judged, which makes it a matter of belief.
This is the falsifiable-contract discipline from Agentic Harness
Engineering (arXiv 2604.25850): an edit carries a prediction that the
next round checks, and an edit whose prediction failed is revised or
rolled back.

## Assessing

`ledger assess` compares each entry with digests of sessions that
started after it:

| Verdict | Meaning | What to do |
|---------|---------|------------|
| `recurred` | The fingerprint appeared again | Revert the commit in `ref`, or rework it. Do this before new work |
| `effective` | Absent from 2 or more later sessions | Keep it. Nothing to do |
| `pending` | Fewer than 2 later sessions | Wait |

Only sessions that came after the change count. The session that
motivated a change cannot vouch for it.

## Limits of the verdict

- `effective` means the signal stopped, and that is not proof the change
  caused it. The task mix shifts between sessions. Treat it as weak
  evidence that accumulates.
- A `retry_loop` on the same command head counts as a recurrence of its
  `bash_failure`, because three failures raise only the loop.
- A fingerprint can recur because the original match was too broad.
  Read the recurrence's evidence line before reverting.
- The verdict is computed by the miner, so a change to the miner can
  move every verdict at once. Commit miner changes separately and do not
  assess entries across a miner change without re-mining.

## When the loop itself is failing

If most assessed entries come back `recurred`, the improvement process is
the problem. That is the trigger for
`Skill(abstract:metacognitive-self-mod)`.
