# GitHub PR Comment Patterns

Reusable patterns for posting comments to GitHub PRs via the `gh` CLI.

For a full review, use `plugins/sanctum/scripts/post_formal_review.py`. It posts
every finding as one formal review with a verdict, on GitHub or GitLab, and
handles lines outside the diff and an existing pending draft. The patterns below
are for single comments and for when the script cannot run.

## Key API Differences

| Endpoint | Use Case | Notes |
|----------|----------|-------|
| `gh pr comment` | General PR comments | Simple, always works |
| `gh api .../reviews` | Inline comments on diff lines | Use `-F` for integers |
| `gh pr review` | Summary with approve/request changes | Final submission |

## Common Mistakes

### Wrong: Individual Comments Endpoint with `line` parameter
```bash
# This will FAIL with HTTP 422
gh api repos/{owner}/{repo}/pulls/{pr}/comments \
  -X POST \
  -f path='file.rs' \
  -f line=63 \  # ERROR: "line" is not a permitted key
  -f body='Comment'
```

### Right: Reviews Endpoint with Comments Array
```bash
# This works correctly
gh api repos/{owner}/{repo}/pulls/{pr}/reviews \
  --method POST \
  -f event="COMMENT" \
  -f body="Review summary" \
  -f 'comments[][path]=file.rs' \
  -F 'comments[][line]=63' \  # Use -F for integers!
  -f 'comments[][body]=Inline comment text'
```

## Pattern: Single Inline Comment

```bash
gh api repos/{owner}/{repo}/pulls/{pr_number}/reviews \
  --method POST \
  -f event="COMMENT" \
  -f body="See inline comment." \
  -f 'comments[][path]=src/auth/jwt.rs' \
  -F 'comments[][line]=63' \
  -f 'comments[][side]=RIGHT' \
  -f 'comments[][body]=`load_secret` falls back to a hard-coded key when `JWT_SECRET` is unset.
A deploy that forgets the variable signs every token with a key that is in the repository.

Should startup fail when `JWT_SECRET` is missing, or should the fallback only apply under a dev flag?'
```

## Pattern: Multiple Inline Comments

For multiple comments, use JSON input via `--input -`:

```bash
gh api repos/{owner}/{repo}/pulls/{pr_number}/reviews \
  --method POST \
  --input - <<'EOF'
{
  "event": "COMMENT",
  "body": "Review with inline comments",
  "comments": [
    {
      "path": "src/auth.rs",
      "line": 26,
      "side": "RIGHT",
      "body": "`register` stores any string as an email. An empty one passes and later breaks the reset mail. Should this reject an address with no `@`, or validate with the existing `is_email` helper?"
    },
    {
      "path": "src/routes.rs",
      "line": 45,
      "side": "RIGHT",
      "body": "optional: `/login` has no rate limit, so a password can be guessed at request speed. The `throttle` middleware used on `/reset` would cover it."
    }
  ]
}
EOF
```

**Note:** The indexed array syntax (`comments[0][path]`) does NOT work with `gh api` - it creates an object instead of an array. Always use JSON input for multiple comments.

## Pattern: General PR Comment (Not Inline)

For findings not on diff lines or when inline fails:

```bash
gh pr comment $PR_NUMBER --body '## Detailed Findings

### IN-SCOPE (Should fix before merge)

#### 1. JWT Fallback Secret (`src/auth/jwt.rs:62-63`)
**Risk**: If deployed without `JWT_SECRET`, tokens use known secret.
**Fix**: Fail-fast on missing secret.

#### 2. Basic Email Validation (`src/routes/auth.rs:26`)
**Risk**: Accepts invalid emails like `@@` or `test@`.
**Fix**: Use proper email validation.'
```

## Pattern: Submit Review with Summary

```bash
# gh takes the verdict as a flag: --comment, --request-changes or --approve
EVENT="--comment"

gh pr review $PR_NUMBER $EVENT --body-file summary.md
```

The body's shape is set by `modules/pr-bar.md`. A worked body, with the
event chosen from the finding counts, is Step 11 of
`command-modules/pr-review/modules/review-workflow-phases-1-4.md`.

## Secondary Strategy

When inline comments fail (line not in diff, API issues):

1. **Try inline first** via reviews API
2. **On failure, fall back to PR comment** with file:line reference in body
3. **Always post a summary comment** with all findings aggregated

The fallback comment opens with the label `post_formal_review.py` gives a
finding outside the diff, location then id and severity, and keeps the
finding comment shape from `suggestion-comments.md` below it:

```bash
gh pr comment $PR_NUMBER --body '`src/auth.rs:45` B1 (blocking)

`parse_token` reads the claims and never checks `exp`, so an expired
token reaches the handler.

Should `parse_token` reject an expired token, or should the middleware?'
```

## Extracting Owner/Repo

```bash
# From remote URL
REMOTE_URL=$(git remote get-url origin)
OWNER_REPO=$(echo "$REMOTE_URL" | sed -E 's/.*github\.com[:/]([^/]+\/[^/.]+).*/\1/')
OWNER=$(echo "$OWNER_REPO" | cut -d'/' -f1)
REPO=$(echo "$OWNER_REPO" | cut -d'/' -f2)

# Or from gh CLI
gh repo view --json owner,name --jq '"\(.owner.login)/\(.name)"'
```

## Getting Commit SHA for Comments

```bash
# Get HEAD commit of the PR
COMMIT_SHA=$(gh pr view $PR_NUMBER --json headRefOid --jq '.headRefOid')

# Or get the latest commit
COMMIT_SHA=$(gh pr view $PR_NUMBER --json commits --jq '.commits[-1].oid')
```
