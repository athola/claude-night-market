# PR/MR Review: Workflow Phases 2-4

Phases 2 through 4 of the review workflow: code analysis, code
quality analysis, synthesis, and review output.

> **See Also**:
> [Main Command](../../../commands/pr-review.md) |
> [Workflow Index](review-workflow.md) |
> [Phase 1](review-workflow-phase-1.md) |
> [Phase 5](review-workflow-phase-5.md) |
> [Phase 6](review-workflow-phase-6.md) |
> [Enforcement](review-workflow-enforcement.md) |
> [Framework](review-framework.md) |
> [Configuration](review-configuration.md)

**Platform Note**: Commands below show GitHub (`gh`) examples.
Check session context for `git_platform:` and consult
`Skill(leyline:git-platform)` for GitLab (`glab`) / Bitbucket
equivalents.

## Workflow

### Phase 2: Code Analysis (Superpowers)

4. **detailed Code Review**
   ```bash
   Skill(superpowers:receiving-code-review)
   ```
   - Analyzes all changed files
   - Checks against best practices
   - Identifies potential issues
   - Suggests improvements

5. **Quality Classification**
   - Security vulnerabilities
   - Performance issues
   - Maintainability concerns
   - Test coverage gaps

### Phase 2.5: Code Quality Analysis

This phase runs on every review. Duplication and tests that pass on revert
are the defects a reviewer reading only the diff misses most often.

**⚠️ ENFORCEMENT CHECK: This phase MUST complete with duplication and redundancy findings documented.**
**If you skip this phase, the workflow is INCOMPLETE.**

Invokes `pensive:code-refinement` patterns:

6. **Duplication & Redundancy Scan**
   ```bash
   # Analyze only changed files for duplication
   CHANGED_FILES=$(gh pr diff $PR_NUMBER --name-only | grep -E '\.(py|ts|js|rs|go)$')

   # Run targeted quality analysis
   # See: pensive:code-refinement
   ```

   **Invoke the full skill:**
   ```
   Skill(pensive:code-refinement)
   ```

   Analysis dimensions (from `pensive:code-refinement`):
   - **Duplication & Redundancy**: Hash-based detection, similar functions, copy-paste
   - **Algorithmic Efficiency**: Time/space complexity, O(n^2) where O(n) works, unnecessary iterations
   - **Clean Code Violations**: Long methods, deep nesting, poor naming, magic values
   - **Architectural Fit**: Coupling violations, paradigm mismatches, leaky abstractions
   - **Anti-Slop Patterns**: Premature abstraction, enterprise cosplay, hollow patterns
   - **Error Handling**: Bare excepts, swallowed errors, happy-path-only code

7. **Quality Findings Classification**

   | Finding | Severity | Action |
   |---------|----------|--------|
   | Exact duplication >10 lines | BLOCKING | Must consolidate |
   | Similar functions 3+ occurrences | IN-SCOPE | Should refactor |
   | Repeated patterns | SUGGESTION | Author discretion |
   | Minor redundancy | SUGGESTION | Optional cleanup |

**Output**: Code quality findings added to review report with consolidation strategies.

### Phase 2.5 Completion Checklist

Before proceeding to Phase 3, verify ALL items are complete:

- [ ] Duplication scan executed on all changed files
- [ ] Redundancy patterns analyzed
- [ ] Findings classified (BLOCKING/IN-SCOPE/SUGGESTION)
- [ ] Consolidation strategies documented for each finding

**If any item above is unchecked, GO BACK and complete Phase 2.5.**

A review without this phase is reported as incomplete.

### Phase 3: Synthesis & Validation

6. **Scope-Aware Triage**
   Each finding evaluated against scope:

   | Finding Type | In Scope? | Action |
   |--------------|-----------|--------|
   | Bug introduced by change | Always | Block |
   | Missing requirement | Yes | Block |
   | Security issue | Always | Block |
   | Refactoring suggestion | No | Backlog → Auto-create issue |
   | Style improvement | No | Ignore |
   | Performance optimization | No | Backlog → Auto-create issue |

7. **Generate Structured Report**
   Combines scope validation with code analysis

8. **Auto-Create Issues for Backlog Items (AUTOMATIC)**

   > **Module Reference**: Auto-issue creation is handled inline by the workflow monitor.

   Items classified as "Backlog" or "Out-of-Scope" are automatically logged to GitHub:

   ```bash
   # For each backlog item
   for item in "${BACKLOG_ITEMS[@]}"; do
     # Check for duplicates first
     EXISTING=$(gh issue list --search "$ITEM_TITLE in:title is:open" --json number --jq '.[0].number // empty')

     if [[ -z "$EXISTING" ]]; then
       # Create issue with appropriate labels
       ISSUE_URL=$(gh issue create \
         --title "[Suggestion] $ITEM_TITLE" \
         --body "## Context
   Identified during PR #$PR_NUMBER review as out-of-scope improvement.

   **Location:** \`$FILE_PATH\`

   ## Description
   $ITEM_DESCRIPTION

   ---
   *Auto-created by /pr-review*" \
         --label "enhancement,low-priority")

       CREATED_ISSUES+=("$ISSUE_URL")
     else
       SKIPPED_ISSUES+=("$ITEM_TITLE (duplicate of #$EXISTING)")
     fi
   done
   ```

   **Report created issues in review summary:**
   ```markdown
   ### Issues Created (Automatic)

   | Title | Issue | Labels |
   |-------|-------|--------|
   | Improve error messages | #115 | enhancement, low-priority |
   | Add rate limiting | #116 | enhancement, low-priority |

   **Skipped (duplicates):** 1
   ```

   **To skip**: Use `--no-auto-issues` flag

### Phase 4: Review Output (required)

After generating findings, output the review. By default this posts
to the PR via GitHub/GitLab API. With `--local`, write the full
report (review summary, test plan, and backlog items) to a local
`.md` file instead.

#### Local Output Mode (`--local`)

When `--local` is passed, skip all API calls and write the report:

```bash
# Default path: .pr-review/pr-<number>-review.md
# Custom path:  whatever the user supplied after --local
LOCAL_PATH="${LOCAL_ARG:-.pr-review/pr-${PR_NUMBER}-review.md}"
mkdir -p "$(dirname "$LOCAL_PATH")"
```

Write the file with all review sections concatenated:

```markdown
# PR Review: #<number> - <title>

Generated: YYYY-MM-DD
Mode: local (not posted to PR)

---

## Change
<the things it touches, then its steps>

Existing: ...
Updated: ...

## Scope Compliance
...

## Review Questions
...

## Blocking Issues (N)
...

## In-Scope Issues (N)
...

## Suggestions (N)
...

## Backlog Items (N)
...

## Revisit (N)
...

## Split, Ask, Test
Split: ...
Ask: ...
Test: ...

---

## Test Plan
...

---

## Recommendation
...
```

After writing, confirm the path to the user:
```
Review written to: <LOCAL_PATH>
```

**Important:** `--local` skips PR description updates, inline
comments, issue creation, and test plan posting. The report
contains everything that would have been posted. Knowledge
capture (Phase 7) still runs.

When `--local` is NOT set, proceed with the default posting
workflow below.

#### Concise Mode (`--concise`)

Post each finding that targets a diff line as a suggestion block, on
GitHub through the reviews API below and on GitLab through a
positioned discussion. Add a sentence beside the block only where the
change would otherwise puzzle the author. The summary review keeps the
bar's opening and closing lines (`modules/pr-bar.md`) and lists only
the findings that fit no suggestion. Skip Phase 5 and
Phase 6. The fence syntax, the GitLab `position` fields, and the cases
where a plain comment is the honest shape are in
`Skill(sanctum:pr-review-playbook)` module `modules/suggestion-comments.md`.

#### Default: Post to PR

8. **Determine PR Number and Check Authorship**
   ```bash
   # Get PR number if not provided
   PR_NUMBER=$(gh pr view --json number -q '.number')

   # CRITICAL: Check if reviewing own PR (approval will fail)
   PR_AUTHOR=$(gh pr view $PR_NUMBER --json author -q '.author.login')
   CURRENT_USER=$(gh api user -q '.login')
   IS_OWN_PR=$([[ "$PR_AUTHOR" == "$CURRENT_USER" ]] && echo "true" || echo "false")

   # If own PR, can only use COMMENT event (not APPROVE/REQUEST_CHANGES)
   if [[ "$IS_OWN_PR" == "true" ]]; then
     echo "Note: Reviewing own PR - will use COMMENT event"
   fi
   ```

9. **Get PR Diff and Head Commit**
   ```bash
   # Get head commit (required for review API)
   COMMIT_ID=$(gh pr view $PR_NUMBER --json headRefOid -q '.headRefOid')

   # Get the diff to identify which lines are reviewable
   gh pr diff $PR_NUMBER > /tmp/pr_diff.txt
   ```

10. **Post One Formal Review (GitHub and GitLab)**

   Post every finding as one review the platform records as a review,
   with a verdict, not as separate PR comments. Write the findings to a
   JSON list of `{id, severity, path, line, body}` (`line` may be null)
   and the summary to a markdown file. The script posts that file as
   the review body unchanged, so it takes the bar's shape: the example
   in step 11, from `Skill(sanctum:pr-review-playbook)` module
   `modules/pr-bar.md`, The Review. Then run:

   ```bash
   python3 plugins/sanctum/scripts/post_formal_review.py \
     --platform github --repo OWNER/REPO --pr "$PR_NUMBER" \
     --findings /tmp/findings.json --summary /tmp/summary.md
   # GitLab: --platform gitlab --project GROUP/PROJECT --pr "$MR_IID"
   ```

   The script does the following:

   - **GitHub:** a pending review gets one thread per finding, then is
     submitted. A finding on a line outside the diff becomes a
     file-level thread, and one in a file the PR does not touch goes in
     the review body.
   - **GitLab:** one draft note per finding, published together with
     `reviewer_state` (`requested_changes` or `reviewed`), plus an
     approval when nothing needs fixing.
   - **Verdict:** it picks the event from the table in step 11,
     including COMMENT on your own PR.

   Exit 3 means you already have a pending draft review on the PR.
   GitHub allows one, and GitLab's publish sends every draft you hold, so
   finishing the review would publish comments you have not sent. Show
   the user the draft count and ask. Rerun with `--pending join` to add
   these findings to the draft and submit them together, or let the user
   submit or discard the draft first. Do not fall back to separate
   comments.

   Exit 4 means the PR merged or closed: put each fix on a follow-up
   branch from the target. Exit 5 means a finding lands on a line with
   an unresolved thread: read the thread, then drop the finding, reply
   there, or rerun with `--overlap post` when it is distinct. See
   `Skill(sanctum:pr-review-playbook)` module `modules/pre-post-checks.md`.

   Bitbucket: no formal review path is verified here. Use the manual
   steps below and say so in the summary.

   Steps 10a and 11 below are the manual fallback when the script
   cannot run.

10a. **Fallback: Post Line-Specific Comments via Reviews API**

   **IMPORTANT:** Use the reviews endpoint with a comments array. The individual comments endpoint does NOT support `line`/`side` parameters reliably.

   For findings on lines IN THE DIFF:
   ```bash
   # Use the reviews API with comments array
   # Note: -F for integers, -f for strings
   gh api repos/{owner}/{repo}/pulls/{pr_number}/reviews \
     --method POST \
     -f event="COMMENT" \
     -f body="Inline comments attached." \
     -f 'comments[][path]=middleware/auth.py' \
     -F 'comments[][line]=45' \
     -f 'comments[][body]=`verify_token` returns True for every token, so an expired or forged JWT passes.
   Any request with an Authorization header reaches the handler: `curl -H "Authorization: Bearer x" /api/me` returns 200.

   Should this verify the signature with the configured key, or reject every token until that lands?'
   ```

   **For multiple inline comments in one review (use JSON input):**
   ```bash
   gh api repos/{owner}/{repo}/pulls/{pr_number}/reviews \
     --method POST \
     --input - <<'EOF'
   {
     "event": "COMMENT",
     "body": "Review with inline comments",
     "comments": [
       {
         "path": "middleware/auth.py",
         "line": 45,
         "side": "RIGHT",
         "body": "The defect, as a fact about this line. The case or event order that triggers it, with its evidence. A suggestion block, or one question naming the options."
       },
       {
         "path": "models/user.py",
         "line": 123,
         "side": "RIGHT",
         "body": "optional: A finding the author may decline, in the same shape."
       }
     ]
   }
   EOF
   ```

   **Note:** The indexed array syntax (`comments[0][path]`) does NOT work - always use JSON input for multiple comments.

   **For findings on lines NOT in the diff** (suggestions on unchanged code):
   ```bash
   # Fall back to PR comment (not inline)
   gh pr comment $PR_NUMBER --body "**[G2] Suggestion for unchanged code**

   Location: app.rs:1933 (not in PR diff - general observation)

   Consider further modularization as this file approaches size thresholds.

   **Suggestion:** Extract SkillCache to its own module."
   ```

11. **Submit Review with Summary**
    ```bash
    # Determine review event based on findings AND authorship
    if [[ "$IS_OWN_PR" == "true" ]]; then
      # Can only comment on own PRs
      EVENT="--comment"
    elif [[ $BLOCKING_COUNT -gt 0 ]]; then
      EVENT="--request-changes"
    elif [[ $IN_SCOPE_COUNT -gt 0 ]]; then
      EVENT="--comment"
    else
      EVENT="--approve"
    fi

    gh pr review $PR_NUMBER $EVENT \
      --body "$(cat <<'EOF'
    ## PR Review Summary

    Adds token checks to the API: the auth middleware first, then the
    user lookup it calls.

    Existing: A request with an expired token reaches the handler.
    Updated: A request with an expired token gets a 401 response.

    - [B1] BLOCKING. A token must be checked for expiry before use.
      `middleware/auth.py:45` reads the claims and never checks `exp`.
    - [B2] BLOCKING. Request input must reach SQL as a parameter.
      `models/user.py:123` joins the user id into the query text.
    - [S1] IN-SCOPE. The plan requires a password reset route.
      No route in this diff serves it.

    Split: None
    Ask: #120, step 1 of 2 (token checks)
    Test: `test_expired_token_rejected` fails on the base, passes here
    EOF
    )"
    ```

**Review Event Selection:**
| Condition | Own PR? | Event |
|-----------|---------|-------|
| Any findings | Yes | `COMMENT` (approval blocked by GitHub) |
| No blocking issues, no in-scope issues | No | `APPROVE` |
| No blocking issues, has in-scope issues | No | `COMMENT` |
| Has blocking issues | No | `REQUEST_CHANGES` |

**Comment Format for Line Comments:**
```markdown
<The defect, as a fact about this line.>
<The case or event order that triggers it, with its evidence.>

<A suggestion block, or one question that names the options.>
```

A SUGGESTION starts with `nit:` or `optional:`. The id and
classification go in the summary review, which takes the shape in
`Skill(sanctum:pr-review-playbook)` module `modules/pr-bar.md`, The
Review. The educational paragraphs stay in the local report. Full
rule: `modules/suggestion-comments.md`, The Finding Comment.

**Key API Differences:**
| Endpoint | Use Case | Notes |
|----------|----------|-------|
| `gh api .../pulls/{n}/reviews` | Inline comments on diff lines | Use `-F` for line numbers (integers) |
| `gh pr comment` | General comments, lines not in diff | Simple, always works |
| `gh pr review` | Summary submission | Use after inline comments |

12. **Document Created Threads for `/fix-pr`**
    After posting all comments, output a summary that can be used by `/fix-pr`:
    ```markdown
    ### Review Threads Created

    | Issue ID | Comment ID | File:Line | Severity | Description |
    |----------|------------|-----------|----------|-------------|
    | B1 | 12345678 | middleware/auth.py:45 | BLOCKING | Missing token validation |
    | B2 | 12345679 | models/user.py:123 | BLOCKING | SQL injection vulnerability |
    | S1 | 12345680 | routes/auth.py:78 | IN_SCOPE | Missing error handling |

    **To resolve these threads after fixing, run:** `/fix-pr {pr_number}`
    ```

    This enables `/fix-pr` to:
    - Reply to each thread with the fix description
    - Resolve the threads via GraphQL
    - Verify all issues have been addressed


> **Next**: [Phase 5](review-workflow-phase-5.md): test plan generation.
