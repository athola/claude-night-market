# Hookify

Behavioral rules and safety checks for any coding agent. Claude Code
runs them through a hook. Other agents, wrapper scripts and git hooks
run the same rules with `scripts/hookify_check.py`.

## Overview

Hookify provides a suite of pre-configured rules that are active immediately
upon installation. These rules protect critical git branches,
prevent destructive operations, and enforce security
and workflow standards without requiring manual configuration.

### Active Rules

The following rules are enabled by default:
- **Git Safety**: Blocks force pushes to `main`/`master`
  and destructive operations like `reset --hard` or `clean -fd`.
  Warnings are issued for risky actions such as interactive rebases
  or soft resets.
- **File Deletion**: Blocks a recursive `rm` of `/` or the home directory.
- **File Management**: Monitors for large binary files
  or large file operations that could bloat the repository or context.
- **Code Standards**: Blocks dangerous dynamic code execution
  and warns about print statements in Python.
  Authentication changes require a security review,
  and new features must comply with `scope-guard` policies.

## Architecture

Hookify uses a `ConfigLoader` to manage behavioral rules.
It searches for user-defined rules in the project's `.claude/` and
`.hookify/` folders, which can override any of the default bundled rules.
A `.hookify/` rule overrides a `.claude/` rule of the same name.
`core/runner.py` loads them for both triggers below.
These configurations are processed by the `RuleEngine` to evaluate tool usage
against the active rule set during execution.
The `hooks/rule_guard.py` hook runs that evaluation on every Bash, Write,
Edit, prompt, and stop event and denies or warns as the rule says.
Bash rules also apply to the `` !`cmd` `` lines a skill injects while it
loads, which PreToolUse never sees. That needs Claude Code 2.1.332 or
later. An older harness runs injected lines without calling the hook,
and bash rules then cover only the commands Claude runs itself. If the guard crashes or times out, the
command runs, as on every other event.
The hook runs under the operator's `python3`. When that interpreter
cannot import PyYAML, the loader reads rule frontmatter with a stdlib
parser that accepts plain and quoted scalars plus the
`conditions:` list, so block rules still block. A rule outside that
subset fails to load and is named in the hook's `systemMessage`.
Bundled rules resolve their locations relative to the plugin's installation
path to ensure portability across different environments.

## Use Without Claude Code

`scripts/hookify_check.py` checks one action against the bundled rules
and the project's rules, then exits 0 when nothing blocks and 2 when a
rule blocks. Messages go to stderr, and `--format json` also prints the
decision on stdout. The project is the git repository around the current
folder, or `--project-dir`:

```bash
python3 plugins/hookify/scripts/hookify_check.py bash --command "git push --force origin main"
python3 plugins/hookify/scripts/hookify_check.py file --path src/app.py
python3 plugins/hookify/scripts/hookify_check.py prompt --text "audit the whole codebase"
echo '{"event": "bash", "command": "rm -rf ~"}' | \
  python3 plugins/hookify/scripts/hookify_check.py --json
```

An agent whose hooks can run a command before a shell call can call it
with `--json`. The object names its `event` and carries these fields, each
a string:

| `event` | Fields |
|---------|--------|
| `bash` | `command` |
| `file` | `file_path`, `new_text` or `content`, and optionally `old_text` |
| `prompt` | `user_prompt` or `text` |
| `stop` | `transcript` (the text, not a path) |

Exit 1 means that nothing was checked: a field is missing, or an option is
wrong. A rule file that cannot be read does not run. Its name goes to
stderr and into `load_errors` in the JSON output, so an `allow` beside one
is not a full check.

This git pre-commit hook checks the staged content of each changed file,
which can differ from the working copy:

```bash
#!/usr/bin/env bash
set -o pipefail
git diff --cached --name-only -z --no-renames --diff-filter=d \
  --ignore-submodules |
  while IFS= read -r -d '' file; do
    git cat-file blob ":0:$file" |
      python3 plugins/hookify/scripts/hookify_check.py file \
        --path="$file" --new-text-file /dev/stdin || exit 1
  done
```

## Installation

```bash
claude plugin marketplace add athola/night-market-flow
claude plugin install hookify@night-market-flow
```

Or from source:

```bash
git clone https://github.com/athola/night-market-flow
claude plugin marketplace add ./night-market-flow
claude plugin install hookify@night-market-flow
```

## Commands

| Command | Description |
|---------|-------------|
| `/hookify:from-hook` | Convert Python SDK hooks to declarative hookify rules |
| `/hookify:install` | Install a rule, category, or bundle (e.g. `--bundle safe-defaults`) |
| `/hookify:list` | List installed and available rules |
| `/hookify:configure` | Configure rule settings |

### Bundles

Per the [inclusive-defaults policy](../../docs/inclusive-defaults.md),
hookify ships a curated `safe-defaults` bundle of warn-only rules. Block-action
rules are intentionally excluded so a default-on bundle install cannot interrupt
legitimate commands.

```bash
python3 plugins/hookify/scripts/install_rule.py --bundle safe-defaults
```

Contents (all `action: warn`):

- `documentation:require-slop-scan-for-docs`
- `git:warn-large-commits`, `git:warn-risky-git`
- `performance:warn-large-file-ops`
- `python:warn-print-statements`
- `workflow:plan-before-large-dispatch`

## Scripts

### Rule Suggester

Analyze project context and suggest relevant rules:

```bash
python plugins/hookify/scripts/rule_suggester.py --project-dir .
```

Detects languages, frameworks, and tooling to recommend appropriate rules.

## Documentation

- **Rule Catalog**: `Skill(hookify:rule-catalog)`
- **Rule Writing**: `Skill(hookify:writing-rules)`
- **Hook Scope**: `Skill(abstract:hook-scope-guide)` (requires abstract plugin)

## Optional Dependencies

| Dependency | Purpose | Fallback |
|------------|---------|----------|
| abstract plugin | `hook-scope-guide` skill for advanced hook patterns | Hookify works fully without it, minus the skill |

Hookify is fully functional without optional dependencies.
The abstract plugin provides additional guidance for advanced hook development
patterns.

## Stewardship

Ways to leave this plugin better than you found it:

- Bundled rule descriptions are an opportunity to add
  "why" annotations explaining the risk each rule guards
- The rule suggester output could include confidence
  scores so users know which suggestions are strongest
- User override examples in `.claude/` would benefit
  from a minimal template showing the override format
- `/hookify:from-hook` conversion could document edge
  cases where Python hooks do not map cleanly to rules

See [STEWARDSHIP.md](../../STEWARDSHIP.md) for the full
stewardship principles guiding this project.

## Credits

Inspired by the original [hookify
plugin](https://github.com/anthropics/claude-code/tree/main/plugins/hookify) by
Daisy Hollman at Anthropic.

Enhanced for Night Market Flow with:
- Zero-config bundled rules
- Portable path resolution via `__file__`
- User override support
- Night-market plugin integration
