---
name: block-root-home-delete
enabled: true
event: bash
action: block
conditions:
  - field: command
    operator: regex_match
    pattern: (?:^|[;&|(`{]|\b(?:then|do|else|if)\s|\b(?:ba|da|k|z)?sh\s+-\w*c\s+["'])[ \t]*(?:\w+=\S*[ \t]+)*(?:(?:sudo|doas|env|command|exec|nohup|time|nice|xargs)\b[^;&|\n]*?\s)?(?:\\|(?:/usr)?/bin/)?rm\b(?=[^;&|\n]*[ \t]-(?:-r|[A-Za-z]*[rR]))(?:(?!\s#)[^;&|\n])*?[ \t](?:["']?/|(?:~|"?\$(?:HOME\b|\{HOME\b[^}\s]*\})"?)(?:/[^\s;&|]*/\.\.)?(?![^/\s;&|)<>`"']))[/.*?{},!\[\]]*["']?(?=[\s;&|)<>`"']|$)
---

A recursive delete of the root or home directory takes the
files of every project on the machine, and nothing brings
them back.
(Care, Reversibility)

**Recursive delete of the root or home directory blocked!**

## What This Blocks

An `rm` with a recursive option (`-r`, `-R`, `--recursive`) when one
of its operands is:

- `/`, or a glob over it such as `/*`
- `~` or `$HOME`, a glob over it such as `~/*`, or a path that ends by
  climbing with `..`, such as `~/project/../..`

A path below them passes, `rm -rf ~/project/build` for one. So does
text that only mentions the command, such as a commit message.

## Safer Alternatives

```bash
# Name the directory to remove
rm -rf ./build

# See what a pattern matches first
ls -d ~/old-*

# Stop when a variable is empty, before it leaves "/" behind
rm -rf "${BUILD_DIR:?}/"
```

## If You Are Sure

Run the command in your own terminal, outside the agent.

## Limits

A regular expression reads the command as text. It does not see a home
directory written out in full (`/home/me`), a path held in another
variable, or a delete by another program (`find / -delete`).

## Related

- `destructive-command-guard`: warns on production-shaped targets
- `block-destructive-git`: blocks irreversible local git operations
