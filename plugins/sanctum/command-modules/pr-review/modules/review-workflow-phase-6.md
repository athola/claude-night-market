# PR/MR Review: Workflow Phase 6

Phase 6 of the review workflow: PR description update.

> **See Also**:
> [Main Command](../../../commands/pr-review.md) |
> [Workflow Index](review-workflow.md) |
> [Phase 1](review-workflow-phase-1.md) |
> [Phases 2-4](review-workflow-phases-2-4.md) |
> [Phase 5](review-workflow-phase-5.md) |
> [Enforcement](review-workflow-enforcement.md) |
> [Framework](review-framework.md) |
> [Configuration](review-configuration.md)

### Phase 6: PR Description Update (required)

**⚠️ ENFORCEMENT CHECK: This phase MUST complete with a `gh api` call to update PR body.**
**If you skip this phase, the workflow is INCOMPLETE.**

After posting the test plan, update the PR description with a summary of the review findings.

16. **Extract Review Summary**

    From the review findings, extract key metrics:
    - Critical issues count
    - Important issues count
    - Suggestions count
    - Verdict (Ready to Merge / Needs Changes)

17. **Generate PR Description Update**

    Apply `scribe:doc-generator` principles when drafting PR descriptions:
    - Ground claims with specifics (commit hashes, file counts, test results)
    - Use direct language, avoid marketing terms
    - No tier-1 slop words: delve, comprehensive, leverage, seamless
    - Active voice preferred

    ```markdown
    ## Summary

    [Extract from PR title/commits or scope artifacts]

    ### Changes

    - [Extracted from commit messages]

    ### Code Review Summary

    | Category | Count |
    |----------|-------|
    | Critical | X |
    | Important | X |
    | Suggestions | X |

    **Verdict**: [Ready to merge | Needs changes] after addressing X issues.

    [View full review](link_to_review_comment)

    ---

    ### Closes
    - Closes #XX (from commit messages or scope artifacts)
    ```

17.5. **Inject Test Plan into PR Description**

    > **Module**: [test-plan-injection](../../shared/test-plan-injection.md)

    Before sending `$NEW_BODY` to the API, check whether
    it contains a detailed test plan section. If missing,
    generate one from the Phase 5 test plan data and
    inject it into the body.

    ```bash
    # --- Detection ---
    # Match recognized test plan headings
    TEST_PLAN_HEADING='##+ (Test [Pp]lan|Manual Test|Verification Steps)'

    HAS_HEADING=$(echo "$NEW_BODY" | grep -ciE "$TEST_PLAN_HEADING" || true)
    CHECKBOX_COUNT=$(echo "$NEW_BODY" | grep -c '- \[[ x]\]' || true)

    if [[ "$HAS_HEADING" -gt 0 ]] && [[ "$CHECKBOX_COUNT" -ge 3 ]]; then
      echo "Test plan already present in PR description, skipping injection"
    else
      echo "No detailed test plan found, injecting..."

      # --- Generation ---
      # Build condensed test plan from Phase 5 data
      # (blocking/in-scope issues already in context from step 13)

      TEST_PLAN="## Test Plan

    ### Prerequisites
    - [ ] Branch is up to date with base branch
    - [ ] Dependencies installed (\`uv sync\` or \`npm install\`)

    ### Verification Steps
    "
      # Append per-area steps from blocking/in-scope issues
      AREA_NUM=1
      for ISSUE in "${BLOCKING_ISSUES[@]}" "${IN_SCOPE_ISSUES[@]}"; do
        ISSUE_ID=$(echo "$ISSUE" | cut -d'|' -f1)
        ISSUE_FILE=$(echo "$ISSUE" | cut -d'|' -f2)
        ISSUE_DESC=$(echo "$ISSUE" | cut -d'|' -f3)

        TEST_PLAN+="
    #### $AREA_NUM. $ISSUE_ID: $ISSUE_DESC
    **Files:** \`$ISSUE_FILE\`

    1. [ ] Review the fix at \`$ISSUE_FILE\`
    2. [ ] Run relevant tests for this area
    3. [ ] Expected: issue resolved, no regression
    "
        AREA_NUM=$((AREA_NUM + 1))
      done

      # Add build and quality gates
      TEST_PLAN+="
    ### Build & Quality Gates
    \`\`\`bash
    make test && make lint
    \`\`\`

    ### Summary
    | Area | Steps | Verified |
    |------|-------|----------|"

      for ISSUE in "${BLOCKING_ISSUES[@]}" "${IN_SCOPE_ISSUES[@]}"; do
        ISSUE_ID=$(echo "$ISSUE" | cut -d'|' -f1)
        TEST_PLAN+="
    | $ISSUE_ID | 3 | [ ] |"
      done

      # --- Injection ---
      # Insert before Code Review Summary if it exists
      if echo "$NEW_BODY" | grep -q '### Code Review Summary'; then
        # Insert test plan before the review summary
        NEW_BODY=$(echo "$NEW_BODY" | sed "/### Code Review Summary/i\\
\\
${TEST_PLAN}\\
\\
---\\
")
      else
        # Append after existing content
        NEW_BODY="${NEW_BODY}

    ---

    ${TEST_PLAN}"
      fi

      echo "Test plan injected into PR description"
    fi
    ```

    **For the prepend flow** (existing description case):
    also check the combined `$NEW_BODY` after prepending
    the review summary. If the original body lacked a test
    plan, the injection adds one between the changes
    section and the review summary.

    **Test plan content sources:**
    - Blocking issues (B1, B2, ...) from Phase 3 triage
    - In-scope issues (S1, S2, ...) from Phase 3 triage
    - Build commands detected from `Makefile` or
      `pyproject.toml`

18. **Update PR Description via API**

    ```bash
    # Get current body
    CURRENT_BODY=$(gh pr view $PR_NUMBER --json body --jq '.body // empty')

    # Check if body is empty or just whitespace
    if [[ -z "${CURRENT_BODY// /}" ]]; then
      echo "PR description is empty - generating from scratch"
      IS_EMPTY=true
    else
      echo "PR description exists - prepending review summary"
      IS_EMPTY=false
    fi

    # Build review summary section
    REVIEW_SUMMARY="### Code Review Summary

    | Category | Count |
    |----------|-------|
    | Critical | $CRITICAL_COUNT |
    | Important | $IMPORTANT_COUNT |
    | Suggestions | $SUGGESTION_COUNT |

    **Verdict**: [Ready to merge | Needs changes] after addressing $BLOCKING_COUNT issues.

    [View full review]($REVIEW_COMMENT_URL)"

    # Generate PR body based on whether it's empty
    if [[ "$IS_EMPTY" == "true" ]]; then
      # Generate full description from scope artifacts

      # Extract summary from commits or scope artifacts
      COMMIT_SUMMARY=$(git log --oneline $(git merge-base HEAD origin/main)..HEAD | head -5 | sed 's/^[a-f0-9]* /- /')

      # Try to extract from plan/spec files
      PLAN_SUMMARY=""
      if [[ -f "docs/plans/plan-$(git branch --show-current).md" ]]; then
        PLAN_SUMMARY=$(head -20 "docs/plans/plan-$(git branch --show-current).md" | grep -E "^## |^- " | head -10)
      elif [[ -f "plan.md" ]]; then
        PLAN_SUMMARY=$(head -20 "plan.md" | grep -E "^## |^- " | head -10)
      fi

      # The repository's own template comes first
      REPO_TEMPLATE=$(ls .github/PULL_REQUEST_TEMPLATE.md \
        .github/pull_request_template.md \
        .github/PULL_REQUEST_TEMPLATE/*.md \
        .gitlab/merge_request_templates/*.md 2>/dev/null | head -1)

      # Draft DRAFTED_BODY from PLAN_SUMMARY and COMMIT_SUMMARY: in the
      # headings of $REPO_TEMPLATE when it is set, otherwise in the
      # pr-bar.md template (Overview, Behavior (Current), Behavior
      # (Desired), Terms, Changes, How It Works (vs. Previous), Tests)
      NEW_BODY="$DRAFTED_BODY

---

$REVIEW_SUMMARY"
    else
      # Prepend review summary to existing body
      NEW_BODY="$REVIEW_SUMMARY

---

$CURRENT_BODY"
    fi

    # Update via API with fallback for token scope issues
    # gh pr edit requires read:org scope which may not be granted
    # gh api PATCH to pulls endpoint only requires repo scope

    # Try direct API first (most reliable, only needs repo scope)
    if gh api "repos/{owner}/{repo}/pulls/$PR_NUMBER" -X PATCH -f body="$NEW_BODY" 2>/dev/null; then
      echo "✅ PR description updated for PR #$PR_NUMBER"
    else
      # Fallback: post description as comment if API fails
      echo "⚠️ Could not update PR description (token may lack required scope)"
      echo "Posting summary as comment instead..."

      gh pr comment $PR_NUMBER --body "## PR Summary (Auto-generated)

$NEW_BODY

---
*Note: Could not update PR description due to token permissions. This summary is posted as a comment instead.*"

      echo "✅ PR summary posted as comment to PR #$PR_NUMBER"
    fi
    ```

    **Token Scope Handling:**

    The `gh pr edit` command may fail with GraphQL errors like:
    ```
    Your token has not been granted the required scopes to execute this query.
    The 'login' field requires one of the following scopes: ['read:org']
    ```

    This happens because `gh pr edit` uses GraphQL which queries organization data.
    The workflow handles this by:
    1. Using `gh api` PATCH endpoint first (only needs `repo` scope)
    2. Falling back to posting as a comment if API fails
    3. Never failing the review due to permission issues

    **Empty Description Handling:**

    When PR description is empty, the command:
    1. **Detects** empty body (null, empty string, or whitespace-only)
    2. **Extracts** summary from:
       - Scope artifacts (`docs/plans/`, `plan.md`, `spec.md`)
       - Recent commit messages (last 5 commits)
    3. **Picks the template**. The repository's own template comes
       first: `.github/PULL_REQUEST_TEMPLATE*` in any letter case, or a
       file under `.gitlab/merge_request_templates/`. With none, it uses the
       template in `Skill(sanctum:pr-review-playbook)` module
       `modules/pr-bar.md`, The Description.
    4. **Creates** the description in that template's headings, then
       appends the review summary (issue counts, verdict)

    Either way the description must name the work item, the step, the
    existing behavior, and the updated behavior. Phase 1 already
    reported a missing one as an IN-SCOPE finding. This phase does not
    edit the author's text to add it.

    **Existing Description Handling:**

    When PR description exists:
    1. **Preserves** existing content unchanged
    2. **Prepends** review summary at top
    3. **Separates** with horizontal rule (`---`)

    **Example Generated Description (empty case, no repository
    template):**

    ```markdown
    ## Overview

    #88: Let a dropped download resume instead of starting over.

    - **Step:** 1 of 2, resume on the same server

    ## Behavior (Current)

    A download that drops at 90% starts again from zero.

    ## Behavior (Desired)

    A download that drops at 90% resumes from the bytes already saved.

    ## Changes

    - The downloader asks the server for only the missing bytes.
    - A partial file is kept after a drop instead of deleted.

    ## How It Works (vs. Previous)

    1. **On a drop:** the partial file stays, where before it was deleted.
    2. **On retry:** the request starts at the saved size, where before
       it started at zero.

    ## Tests

    1. `test_resume_after_drop`

    ---

    ### Code Review Summary

    | Category | Count |
    |----------|-------|
    | Critical | 0 |
    | Important | 0 |
    | Suggestions | 9 |

    **Verdict**: Ready to merge after addressing 0 issues.

    [View full review](https://github.com/owner/repo/pull/100#issuecomment-123456)
    ```

19. **Confirm PR Description Updated**

    ```bash
    # Verify description was updated
    gh pr view $PR_NUMBER --json body --jq '.body | length > 0'

    # Check for review summary marker
    gh pr view $PR_NUMBER --json body --jq '.body | contains("Code Review Summary")'
    ```

### Phase 6 Completion Checklist

Before completing the review, verify ALL items are complete:

- [ ] Review summary extracted with issue counts
- [ ] PR description updated with summary table
- [ ] `gh api repos/.../pulls/$PR_NUMBER -X PATCH` executed
- [ ] Confirmation output: "✅ PR description updated for PR #$PR_NUMBER"

**If any item above is unchecked, GO BACK and complete Phase 6.**


> **Next**: [Enforcement](review-workflow-enforcement.md): required output verification and options.
