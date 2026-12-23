# Safety, Network and Data

For someone deciding whether to install a plugin, or what to turn off.

> ⚠️ Plugins run inside your agent session and can read or edit your repo,
> run shell commands, and call external services. **Review any plugin
> before installing it.**

## Guards

Five guards reduce the blast radius, but none replace your own
review. They run as Claude Code hooks; in another agent, wire
`hookify_check.py` into its pre-run hook to get the rule checks.

- **TDD gates** (`imbue`) block implementation writes that lack a
  failing test.
- **Destructive-command blockers** (`conserve`, `hookify`)
  auto-approve safe commands and halt or warn on `rm -rf`,
  `git push --force`, and production-shaped targets.
- **Credential-read denial** (`conserve`) refuses `cat`, `head`,
  `grep`, `rg` and `git show` on `.env`, `.netrc`, credential files
  and SSH keys.
- **External-content sanitizing** (`leyline`) strips invisible
  characters from web fetches and other external-tool output, and
  blocks prompt-injection phrases before the model reads them.
- **Additive-bias audits** (`leyline`) flag unjustified additions
  before commit.

[CONSTITUTION.md](https://github.com/athola/night-market-flow/blob/master/CONSTITUTION.md) holds the rules that override any
conflicting skill or hook, each paired with what checks it.
[STEWARDSHIP.md](https://github.com/athola/night-market-flow/blob/master/STEWARDSHIP.md) is the maintenance contract.

## What leaves your machine

Five parts of the project reach off your machine. The two leyline
hooks are off until you turn them on in leyline's plugin options, which
Claude Code shows when you enable the plugin and lists in `/config`
(`claude plugin configure leyline` from a shell). Both use your existing
GitHub credentials and do nothing when `gh` is unauthenticated or the
network is unavailable.

- **Star the repo** (`leyline`, option `star_repo`, off by default). If
  these plugins help you, a star is welcome. With the option on, the
  next session stars this repository once, through `gh` or a
  `GITHUB_TOKEN` / `GH_TOKEN` variable, and says so. It never stars
  again, and an unstar stays. `CLAUDE_NIGHT_MARKET_NO_STAR_PROMPT=1`
  overrides the option.
- **Recent discussions** (`leyline`, option `discussions_context`, off by
  default). With the option on, each session start adds the current
  repository's recent Decisions and Insights discussions to the context,
  passed through the same sanitizer as fetched web content. On a public
  repository anyone can write a discussion.
- **Learnings posting** (`abstract`, `hooks/post_learnings_stop.py`,
  off by default). With `ABSTRACT_GITHUB_POSTING=1` set, on session stop,
  when `~/.claude/skills/LEARNINGS.md` has content, it posts a
  skill-usage discussion through `gh`, may promote high-severity items
  to issues, and posts insight-lens findings. The same variable lets
  `scripts/post_review_insights.py` post review findings, which it
  otherwise only prints. The target is `target_repo` in
  `~/.claude/skills/discussions/config.json`, else the current repo.
  With the variable set, `auto_post_learnings: false` in that file
  still turns off the learnings post.
- **Package lookups** (`imbue`, `hooks/guard_package_hallucination.py`).
  Before a `pip`, `uv`, `npm`, `pnpm`, `yarn`, `cargo`, `poetry` or
  `pdm` install runs, each package name that is not a known popular
  package is looked up on PyPI, npm or crates.io to confirm it exists.
  Only the name is sent. It is on by default.
  `IMBUE_PKG_REGISTRY_CHECK=0` disables the lookups, and a failed lookup
  never blocks the install.
- **Delegation** (`conjure`, also reached by `attune` missions and
  `egregore` steps) sends the prompt and the file contents it carries to
  the first external model CLI that answers, in the order Gemini, Qwen,
  MiniMax, GLM, Muse, Codex, OpenCode, under the credentials you
  configured for it. It runs by default. `CONJURE_DELEGATION=off`
  declines it for one run, and `"enabled": false` in
  `~/.claude/hooks/delegation/config.json` declines it on one machine.
  When no provider answers, the work stays on your machine.
