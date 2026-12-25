# Skills Showcase: a real Claude Code session with this checkout's plugins
#
# USAGE: from the project root, signed in to Claude Code, with network:
#   vhs assets/tapes/skills-showcase.tape
#   make tapes-subtitles
#
# Output: assets/gifs/skills-showcase.gif
Output assets/gifs/skills-showcase.gif

Set FontSize 14
Set Width 1000
Set Height 700
Set Theme "Catppuccin Mocha"
Set TypingSpeed 60ms
Set Framerate 12
Set Shell "bash"
Set Padding 20

# Setup, not recorded. `claude` loads the plugin from this checkout, not an
# installed copy, and leaves out personal settings, status line and
# connectors. Its tools can read and nothing else, so no prompt interrupts.
# The first launch accepts the folder trust question when there is one.
Hide
Type `claude() { command claude --plugin-dir plugins/parseltongue --setting-sources "" --strict-mcp-config --model sonnet --permission-mode default --tools Skill,Agent,Read,Glob,Grep "$@"; }` Enter
Type "export DISABLE_AUTOUPDATER=1; unset CLAUDECODE CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SESSION_ID; clear" Enter
Type "claude" Enter
Sleep 8s
Enter
Sleep 5s
Ctrl+C
Sleep 300ms
Ctrl+C
Sleep 3s
Type "clear" Enter
Sleep 1s
Show

Type "# Night Market Flow: captured workflows for AI coding agents" Enter
Sleep 1500ms
Type "claude" Enter
Sleep 6s

Type "What does the parseltongue plugin give me? List its skills and agents, one short line each."
Sleep 500ms
Enter
# Time to answer and to read it. The text that marks the end of an answer
# changes between Claude Code versions, so there is nothing safe to wait for.
Sleep 17s

Type "/clear" Enter
Sleep 3s
Type "My async endpoint is slow. Which parseltongue skills do I run, in what order? Be brief."
Sleep 500ms
Enter
Sleep 20s
