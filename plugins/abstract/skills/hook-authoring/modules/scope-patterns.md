# Hook Scope Patterns and Troubleshooting

Patterns, security notes, migrations and fixes for hooks once their scope
is chosen.

## Common Patterns by Scope

### Plugin Hook Patterns

**Validation**: Check files match plugin's expected format
```json
{
  "PreToolUse": [{
    "matcher": "Edit",
    "hooks": [{"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/validate.sh"}]
  }]
}
```

> **Note**: Use string matchers. Filter by file pattern inside the hook script.

**Auto-completion**: Suggest plugin-specific completions
```json
{
  "PostToolUse": [{
    "matcher": "Read",
    "hooks": [{"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/suggest-completions.py"}]
  }]
}
```

### Project Hook Patterns

**Protection**: Block dangerous operations on sensitive paths
```json
{
  "PreToolUse": [{
    "matcher": "Edit",
    "hooks": [{
      "type": "command",
      "command": "fp=$(jq -r '.tool_input.file_path // empty'); if [[ \"$fp\" == */production/* ]]; then exit 1; fi"
    }]
  }]
}
```

**Enforcement**: Require tests, linting, or builds
```json
{
  "Stop": [{
    "hooks": [{
      "type": "command",
      "command": ".claude/hooks/check-all-tests-passed.sh"
    }]
  }]
}
```

### Global Hook Patterns

**Auditing**: Log all operations for personal review
```json
{
  "PostToolUse": [{
    "hooks": [{
      "type": "command",
      "command": "payload=$(cat); name=$(echo \"$payload\" | jq -r '.tool_name'); input=$(echo \"$payload\" | jq -c '.tool_input'); echo \"$name: $input\" >> ~/.claude/audit.log"
    }]
  }]
}
```

**Safety**: Universal dangerous command detection
```json
{
  "PreToolUse": [{
    "matcher": "Bash",
    "hooks": [{
      "type": "command",
      "command": "~/.claude/hooks/safety-check.sh"
    }]
  }]
}
```

## Security Considerations

### Plugin Hooks
- **Security Review**: Audited during plugin installation
- **User Consent**: Users enable plugin knowing hooks will run
- **Scope Limitation**: Limited to plugin's stated purpose
- **Transparency**: Hooks visible in plugin source

### Project Hooks
- **Team Visibility**: All team members see hook definitions
- **PR Review**: Changes reviewed in pull requests
- **Consensus**: Should reflect team agreement
- **Documentation**: Document purpose in repo

### Global Hooks
- **Personal Risk**: Execute with your credentials everywhere
- **Unexpected Effects**: Can affect all projects
- **Review Carefully**: Test thoroughly before adding
- **Keep Private**: Never commit to any repo

## Migration Patterns

### Plugin to Project

When a plugin hook should become project-specific:

```bash
# Copy from plugin
cp plugins/my-plugin/hooks/hooks.json .claude/hooks/

# Customize for project
# Edit .claude/hooks/hooks.json to remove plugin-specific logic
```

### Project to Global

When a project hook should apply to all your projects:

```bash
# Extract to global hooks
cat .claude/settings.json | jq '.hooks' >> ~/.claude/settings.json

# Remove from project
# Remove hook from .claude/settings.json
```

### Global to Plugin

When your personal hook would benefit all plugin users:

```bash
# Create plugin hooks directory
mkdir -p plugins/my-plugin/hooks/

# Move hook to plugin
# Copy hook logic to plugins/my-plugin/hooks/hooks.json

# Update paths to use ${CLAUDE_PLUGIN_ROOT}
```

## Troubleshooting Scope Issues

### Hook Not Executing

**Check scope activation:**
```bash
# Verify plugin is enabled
claude plugins list

# Check project hooks exist
cat .claude/settings.json

# Verify global hooks exist
cat ~/.claude/settings.json
```

### Hook Executing Unexpectedly

**Check all scopes:**
```bash
# Check which hooks are active
claude hooks list

# Disable plugin temporarily
claude plugins disable my-plugin

# Remove project hook
# Edit .claude/settings.json
```

### Conflicting Hooks

**Identify source:**
```bash
# Show all active hooks
claude hooks list --verbose

# Check precedence order
# Global → Project → Plugin
```

## Best Practices

### Plugin Hooks
1. Use plugin-relative paths (`${CLAUDE_PLUGIN_ROOT}`)
2. Document hooks in plugin README
3. Make hooks optional when possible
4. Test with plugin enabled/disabled

### Project Hooks
1. Document purpose in README or HOOKS.md
2. Review in PRs like other code changes
3. Keep focused on project-specific needs
4. Avoid personal preferences

### Global Hooks
1. Test thoroughly before deploying
2. Document in personal notes
3. Review periodically for relevance
4. Consider security implications

## Related Modules

See the Module References section in `SKILL.md` for the full module list and
what each one covers.
