# Project hooks

Hooks registered in `.claude/settings.json`. They run for anyone working
in this checkout, and they are not shipped with any plugin.

## slop_scan_before_post.py

A `PreToolUse` hook on `Bash`. It blocks a `gh` command that posts prose
to an issue, a pull request, a release or a Discussion when the body
carries a slop marker: an em dash, a smart quote, an arrow or a double
dash in prose, `+` as a conjunction, or a tier-1 word from
`.claude/rules/slop-scan-for-docs.md`.

It reads the body from `--body`, `--body-file`, `gh api -f body=...`,
`gh api -F body=@file`, every variable of a `gh api graphql` call, and
`gh api --input file.json`, including each line comment in a review
payload. Code spans and fenced blocks are
removed first, so a quoted shell command does not trip it.

A body piped on stdin (`--body-file -`) or written in an editor cannot
be read in advance and passes unscanned. When no body can be isolated,
only the unicode markers are matched against the whole command.

Tests: `tests/unit/test_slop_scan_before_post.py`.
