---
name: red-team-review
description: Red-team a merge request, pull request, commit, or working tree for surface area, security, bugs, and blast radius. Review-only.
---

# Red-Team Review Command

Red-team one change and report what it touches, what an attacker can do
with it, which bugs normal use will reach, and what breaks if it is
wrong. The command reads and reports. It changes no code unless you ask
for fixes.

## Usage

```bash
# Uncommitted changes and the current branch
/red-team-review

# A GitLab merge request
/red-team-review !207
/red-team-review https://gitlab.com/group/project/-/merge_requests/207

# A GitHub pull request, or a range of them
/red-team-review 360
/red-team-review 353-362

# A commit or a range
/red-team-review 1a2b3c4
/red-team-review main..feature

# The files that implement a feature
/red-team-review --feature "download retry"
```

## What It Does

Invoke `Skill(pensive:red-team-review-playbook)`. The skill carries the
seven passes, the bar a finding must clear, and the report shape.

## See Also

- `/bug-review`: bug hunting without a change under review
- `/harden`: security posture of the whole repository
- `/full-review`: several review angles chosen for you
