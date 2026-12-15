---
name: hooks-eval
description: Evaluate all hooks in a plugin for quality and compliance
usage: /hooks-eval [plugin-path]
---

# Hooks-Eval

Evaluate every hook a plugin registers. Two existing validators supply
the mechanical checks, and the playbook skill supplies the rubric the
session scores each hook against.

Invoke `Skill(abstract:hooks-eval-playbook)`, which carries the evaluation
criteria, the SDK hook types and the integration points.

## When To Use

- Evaluating all hooks in a plugin at once
- Comparing hooks within a plugin against one rubric
- Reviewing a plugin's hooks before a release

## When NOT To Use

- Validating one hook: use /validate-hook
- Creating a hook: use /create-hook

## Usage

```bash
/hooks-eval                  # the current plugin
/hooks-eval plugins/sanctum  # another plugin directory
```

## Implementation

Run both checks against the plugin directory (default `.`):

```bash
PLUGIN="${1:-.}"
# hooks.json shape, known event names, and every command's script exists
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/validate_plugin.py" "$PLUGIN"
# hooks.json syntax and required fields
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hook_validator.py" "$PLUGIN/hooks/hooks.json" -v
```

`hook_validator.py` also takes a Python file, but its Python mode checks
SDK hooks (`AgentHooks` subclasses). For a command hook script it warns
that no class was found, which is expected.

Then read each script that `hooks.json` registers and score it against
the rubric in `Skill(abstract:hooks-eval-playbook)`: security,
performance, compliance, reliability and maintainability. Report one
row per hook with its score and the findings behind it.

## Exit Codes

Each validator exits 0 on success, 1 on warnings, and 2 (hook_validator)
or 1 (validate_plugin) on errors. Report both results before the rubric
scores.

## Related Commands

- `/validate-hook` - Individual hook validation
- `/validate-plugin` - Complete plugin structure validation
- `/skills-eval` - Skill quality evaluation

## Related Skills

- `Skill(abstract:hooks-eval-playbook)` - the scoring rubric
  (`modules/evaluation-criteria.md`) and SDK hook types
  (`modules/sdk-hook-types.md`)
- `Skill(abstract:hook-scope-guide)` - where a hook belongs
