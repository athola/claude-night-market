# Claude Night Market

## Writing style

These rules apply to replies and to text written for people.

- Use plain English. Stay concise and skip overused metaphors.
- No AI crutches: overused phrases, contrast cliches ("it's not X, it's
  Y"), filler transitions, and excessive em dashes.
- Give hard length limits as numbers ("under 150 words"), not "be
  concise". Default to replies under 150 words unless the task needs
  more.
- Lead with the answer, then only the context that is needed.
- Do not agree with the user's assumptions by default. Flag flaws.

Two caveats from the research behind ADR-0032
(`docs/adr/0032-style-rules-are-enforced-by-the-detector.md`):

- "Lead with the answer" orders the finished reply. Reason first, then
  put the conclusion at the top. Answering before reasoning costs
  accuracy.
- Before agreeing with a stated position, restate it as a question and
  answer it under the opposite assumption. A bare "do not agree" rule
  is weak and can backfire.

The slop catalog is enforced after drafting by
`scripts/slop_score.py --audit` and the rules in `.claude/rules/`, and
for `gh` posts by `.claude/hooks/slop_scan_before_post.py`. This
block is the maintainer's choice and the first thing to remove if long
replies turn thin.
