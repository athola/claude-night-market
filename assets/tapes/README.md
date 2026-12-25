# VHS Tapes Directory

VHS tape files for generating tutorial GIFs.

## Available Tapes

| Tape | Output | Description | Duration | Strategy |
|------|--------|-------------|----------|----------|
| [skills-showcase.tape](skills-showcase.tape) | [skills-showcase.gif](../gifs/skills-showcase.gif) | A real Claude Code session asks about a plugin | ~63s | Live session |

## Post-Processing

The showcase GIF carries a timed narration band. After re-recording
with VHS, run `make tapes-subtitles` (or `bash
assets/tapes/add-subtitles.sh`) to burn it back on. The timestamps in
that script follow the tape's typing and Sleep beats, so re-time them
when the tape changes.

## Recording Instructions

### Prerequisites

- **VHS** (Charmbracelet): `brew install vhs` or `go install github.com/charmbracelet/vhs@latest`
- **ffmpeg**: Usually pre-installed with VHS

- **Claude Code**, signed in, with network access. The tape runs a real
  session with this checkout's `parseltongue` plugin and read-only tools.
  Your settings, status line and connectors are left out. The recording
  still shows your plan name and the folder name.

### Generate GIF

```bash
# Single tape
vhs assets/tapes/skills-showcase.tape

# Verify output
ls -lh assets/gifs/skills-showcase.gif
```

### Using the Tutorial-Updates Skill

For automated generation with validation:

```
/update-tutorial skills-showcase
```

This will:
1. Validate tape commands locally
2. Generate the GIF via VHS
3. Update documentation (docs/ and book/)
4. Integrate into README and SUMMARY

## Tape Format

VHS tapes use a simple command syntax:

```tape
# Metadata annotations
# @step Step Title
# @docs-brief Concise documentation text
# @book-detail Extended educational text

Output path/to/output.gif
Set FontSize 14
Set Width 1400
Set Height 800
Set Theme "Catppuccin Mocha"

Type "command here"
Enter
Sleep 2s
```

### Annotations

- `@step` - Step heading in generated markdown
- `@docs-brief` - Text for project docs (concise, action-oriented)
- `@book-detail` - Text for technical book (detailed, educational)

These annotations are parsed by the `tutorial-updates` skill to generate dual-tone documentation.

## Best Practices

1. **Keep it focused**: 20-60 seconds max (shorter = less memory)
2. **Use sleeps liberally**: Allow viewers to read output
3. **Clear between sections**: Use `clear` to reset the screen
4. **Show real value**: Demonstrate actual project workflows
5. **Annotate thoroughly**: `@docs-brief` and `@book-detail` enable automation

## Memory Optimization (WSL/Zellij)

To prevent terminal crashes when generating GIFs:

1. **Use smaller dimensions**: 900x700 or smaller (not 1400x800)
2. **Prefer demo scripts**: Instead of slow API calls
   - Demo scripts are deterministic
   - Complete in seconds vs. minutes
   - Generate fewer frames for ffmpeg
   - Show real content from codebase
3. **Monitor memory**: Check `free -h` before generating
4. **Use timeout**: `timeout 120s vhs tape.tape` to prevent hangs

### Demo Script Strategy

For tutorials that would require slow API calls:

```bash
#!/bin/bash
# .claude-demo.sh - Fast, deterministic demonstration
# Instead of: echo "prompt" | claude -p --print (takes 20s)
# Use: Custom script that shows same concept in 2s
```

Benefits:
- **Fast**: Completes in seconds
- **Deterministic**: Same output every recording
- **Offline**: No API dependencies
- **Memory-safe**: Fewer frames to process
- **Authentic**: Shows real files and content from codebase

## See Also

- [Tutorial Updates Skill](../../plugins/sanctum/skills/tutorial-updates/SKILL.md)
- [VHS Documentation](https://github.com/charmbracelet/vhs)
- [Scry Plugin](../../plugins/scry/) - Media generation capabilities
