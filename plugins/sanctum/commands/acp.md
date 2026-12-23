---
description: Type check, stage, commit, and push to the current branch, then read CI. One-shot git add-commit-push.
---

# Add, Commit, Push

Type check, stage all changes, commit with a conventional message,
push to the current branch, and read CI for the pushed commit. One-shot
workflow for when changes are ready to go.

## Steps

1. **Gather context** (run in parallel):
   - `git status -sb`
   - `git diff --stat` (unstaged and staged)
   - `git diff` (full diff for commit message)
   - `git log --oneline -5`
   - `git branch --show-current`
   - `git rev-parse --abbrev-ref @{upstream} 2>/dev/null` (check if tracking remote)

2. **If no changes exist** (nothing staged or unstaged), tell the
   user and stop.

3. **Type check** with the project's own command: `make typecheck` where
   the Makefile has that target, otherwise the type checker the project
   configures (`mypy`, `ty`, `tsc --noEmit`, `cargo check`). A lint
   target often leaves it out, so a clean lint does not cover it. Fix
   what it reports before staging. If the project has no type checker,
   say so in the report and go on.

4. **Stage all changes**:
   - `git add` each changed and untracked file by name
   - Do NOT use `git add -A` or `git add .`
   - Do NOT stage `.env`, credentials, or secrets files
   - Do NOT stage `.claude/state/` directory

5. **Draft a conventional commit message** following the same rules
   as `/commit-msg`:
   - Type: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`,
     `style`, `perf`, `ci`
   - Scope: from the changed directory or module
   - Summary: imperative mood, 50 chars max
   - Body: why, wrapped at 72 chars (the diff shows what)
   - No AI attribution, no emojis, no slop

6. **Commit** with the drafted message. Record HEAD first, so step 7
   has something to compare against. Use a HEREDOC:
   ```bash
   before=$(git rev-parse HEAD)
   git commit -m "$(cat <<'EOF'
   <message>
   EOF
   )"
   ```

7. **Verify HEAD advanced** before treating the commit as landed:
   ```bash
   test "$(git rev-parse HEAD)" != "$before" && echo "committed" || echo "ABORTED"
   git status --short
   ```
   An auto-fixing hook (Ruff - Fix, ruff format, prettier,
   trailing-whitespace) rewrites a staged file and aborts the commit.
   Its output tail reads "Passed / Restored changes from patch",
   which is indistinguishable at a glance from a successful run, so
   tailing hook output is not evidence that the commit landed. HEAD
   is. See discussion #614.

8. **If HEAD did not advance**, read the failure rather than retrying
   blind. A `MM` row in `git status --short` means the hook rewrote a
   file you had staged: re-stage the hook-fixed copy (`git add` the
   `MM` paths) and commit again. Any other cause, fix the reported
   issue. Do NOT use `--no-verify`.

9. **Push** to the current branch:
   - If tracking a remote branch: `git push`
   - If no upstream set: `git push -u origin <branch>`

10. **Read CI** for the pushed commit, by its hash. A local pass does not
    stand in for it: the runner can have other tool versions.
    ```bash
    sha=$(git rev-parse HEAD)
    gh api "repos/{owner}/{repo}/commits/$sha/check-runs?per_page=100" \
      --jq '"\(.total_count) checks", (.check_runs[]
        | (.conclusion // .status) as $state
        | select(["success", "skipped", "neutral"] | index($state) | not)
        | "\(.name): \($state) \(.html_url)")'
    ```
    - The list under the count is every check that has not passed. CI is
      green when the count is above zero and nothing follows it. A page
      holds 100, so above that read `&page=2` and on.
    - `0 checks` means CI has not started, not that it passed. If it is
      still 0 after two minutes, report that no CI ran.
    - While any check is queued or in progress, wait and read again. Run
      the wait in the background so the session is not held.
    - For a failed check, read its log and find the cause.

    On GitLab use `glab ci status`. See `Skill(leyline:git-platform)`.

11. **Report** the commit hash, branch, remote URL, and the CI result:
    green, the failed checks with their cause, or still running. Do not
    call the work done while CI is red or unread.
