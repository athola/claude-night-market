# PR/MR Review: Workflow Phase 1

Phase 1 of the review workflow: scope establishment, then version
validation (1.5) and slop detection (1.7).

> **See Also**:
> [Main Command](../../../commands/pr-review.md) |
> [Workflow Index](review-workflow.md) |
> [Phases 2-4](review-workflow-phases-2-4.md) |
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

### Phase 1: Scope Establishment (Sanctum)

1. **Discover Scope Artifacts**
   ```bash
   # Search in priority order:
   1. docs/plans/*-<branch-name>*.md
   2. plan.md or spec.md
   3. tasks.md with completed items
   4. PR description and commit history
   ```

2. **Locate the decision record**

   Record whether the need (Q1) and the approach (Q2) were settled
   before this PR, and where: `settled (<link>)` or `unsettled`. Lookup
   order, the design-bearing test and the REVISIT routing are in
   `skills/pr-review-playbook/modules/review-questions.md`.

3. **Check Existing Backlog for Context**
   ```bash
   # Check for existing backlog files to avoid duplicate issue creation
   ls docs/backlog/*.md 2>/dev/null
   # Key files to check:
   # - docs/backlog/queue.md - Active backlog items with worthiness scores
   # - docs/backlog/technical-debt.md - Known technical debt items
   ```

   If these files exist:
   - Cross-reference out-of-scope items against existing entries
   - Avoid creating duplicate GitHub issues for items already tracked
   - Link new issues to related existing items when appropriate

4. **Establish Requirements Baseline**
   ```markdown
   This PR aims to: [extracted from artifacts]

   Requirements:
   1. [Requirement from plan]
   2. [Requirement from spec]
   3. [Requirement from tasks]
   ```

5. **Record the Ask and Check the Description**
   Record the work item as `#N` and which step of it this PR is. Check
   the description now, before any review posts: it names the work
   item, the step, the existing behavior, and the updated behavior.
   Each one missing is an IN-SCOPE finding. Rule:
   `Skill(sanctum:pr-review-playbook)` module `modules/pr-bar.md`.

### Phase 1.5: Version Validation

This phase runs on every review unless `--skip-version-check` is passed,
because a version mismatch ships a release nobody can install cleanly.

Before proceeding to code analysis, validate version consistency across all version-bearing files.

**Bypass Conditions (any of):**
- CLI flag: `--skip-version-check` provided
- GitHub label: PR has `skip-version-check` label
- PR description: Contains `[skip-version-check]` marker

**Validation Process:**

1. **Check if bypass requested**
   ```bash
   # Check CLI flag (handled by command parsing)
   SKIP_VERSION_CHECK=false

   # Check PR label
   if gh pr view $PR_NUMBER --json labels --jq '.labels[].name' | grep -q "skip-version-check"; then
     SKIP_VERSION_CHECK=true
     echo "⚠️ Version validation bypassed via GitHub label"
   fi

   # Check PR description
   if gh pr view $PR_NUMBER --json body --jq '.body' | grep -q "\[skip-version-check\]"; then
     SKIP_VERSION_CHECK=true
     echo "⚠️ Version validation bypassed via PR description marker"
   fi
   ```

2. **Detect version changes in PR diff**
   ```bash
   # Key version files to check
   VERSION_FILES=(
     ".claude-plugin/marketplace.json"
     "CHANGELOG.md"
     "CHANGELOG"
     "package.json"
     "pyproject.toml"
     "Cargo.toml"
     "setup.py"
     "VERSION"
   )

   VERSION_CHANGED=false
   for file in "${VERSION_FILES[@]}"; do
     if gh pr diff $PR_NUMBER --name-only | grep -qF "$file"; then
       # Check if version-related lines changed
       if gh pr diff $PR_NUMBER | grep -qE "^\+.*version|^\+.*## \["; then
         VERSION_CHANGED=true
         echo "Version change detected in $file"
         break
       fi
     fi
   done

   # If no version changed and not a release PR, skip validation
   if [[ "$VERSION_CHANGED" == "false" ]]; then
     echo "✅ Version validation: N/A (no version files changed)"
     # Skip to Phase 2
   fi
   ```

3. **Run detailed version validation**

   If version files changed, invoke the version validation module:

   ```bash
   # Load module
   # See: plugins/sanctum/skills/pr-review-playbook/modules/version-validation.md

   # Project type detection
   PROJECT_TYPE=""
   if [[ -f ".claude-plugin/marketplace.json" ]]; then
     PROJECT_TYPE="claude-marketplace"
   elif [[ -f "pyproject.toml" ]]; then
     PROJECT_TYPE="python"
   elif [[ -f "package.json" ]]; then
     PROJECT_TYPE="node"
   elif [[ -f "Cargo.toml" ]]; then
     PROJECT_TYPE="rust"
   fi

   # Run validations based on project type
   ```

4. **For Claude Marketplace Projects**

   ```bash
   if [[ "$PROJECT_TYPE" == "claude-marketplace" ]]; then
     echo "### Version Validation: Claude Marketplace"

     # Get ecosystem version from pyproject.toml (source of truth)
     ECOSYSTEM_VERSION=$(grep -E '^version\s*=' pyproject.toml | head -1 | sed 's/.*"\(.*\)".*/\1/')
     echo "Ecosystem version (pyproject.toml): $ECOSYSTEM_VERSION"

     # Check CHANGELOG has entry for new version
     if [[ -f "CHANGELOG.md" ]]; then
       if ! grep -q "\[$ECOSYSTEM_VERSION\]" CHANGELOG.md; then
         echo "[B-VERSION] CHANGELOG.md missing entry for version $ECOSYSTEM_VERSION"
         echo "  Fix: Add release entry to CHANGELOG.md"
       else
         echo "  ✓ CHANGELOG.md has entry for $ECOSYSTEM_VERSION"
       fi
     fi

     # Check pyproject.toml versions across all plugins
     PYPROJECT_MISMATCHES=()
     for pyproject in plugins/*/pyproject.toml; do
       PLUGIN_NAME=$(dirname "$pyproject" | xargs basename)
       PLUGIN_VERSION=$(grep -E '^version\s*=' "$pyproject" | head -1 | sed 's/.*"\(.*\)".*/\1/')

       if [[ "$PLUGIN_VERSION" != "$ECOSYSTEM_VERSION" ]]; then
         PYPROJECT_MISMATCHES+=("$PLUGIN_NAME: pyproject=$PLUGIN_VERSION, expected=$ECOSYSTEM_VERSION")
         echo "[B-VERSION] pyproject.toml version mismatch for $PLUGIN_NAME"
         echo "  Expected: $ECOSYSTEM_VERSION"
         echo "  Actual (plugins/$PLUGIN_NAME/pyproject.toml): $PLUGIN_VERSION"
         echo "  Fix: Update plugin pyproject.toml to match ecosystem version"
       fi
     done

     # Check plugin.json versions match pyproject.toml (BLOCKING)
     PLUGIN_JSON_MISMATCHES=()
     for plugin_json in plugins/*/.claude-plugin/plugin.json; do
       PLUGIN_NAME=$(dirname "$(dirname "$plugin_json")" | xargs basename)
       JSON_VERSION=$(jq -r '.version' "$plugin_json")
       PYPROJECT_VERSION=$(grep -E '^version\s*=' "plugins/$PLUGIN_NAME/pyproject.toml" | head -1 | sed 's/.*"\(.*\)".*/\1/')

       if [[ "$JSON_VERSION" != "$PYPROJECT_VERSION" ]]; then
         PLUGIN_JSON_MISMATCHES+=("$PLUGIN_NAME: plugin.json=$JSON_VERSION, pyproject.toml=$PYPROJECT_VERSION")
         echo "[B-VERSION] plugin.json version mismatch for $PLUGIN_NAME"
         echo "  plugin.json: $JSON_VERSION"
         echo "  pyproject.toml: $PYPROJECT_VERSION (source of truth)"
         echo "  Fix: Update plugin.json to match pyproject.toml version"
       else
         echo "  ✓ $PLUGIN_NAME: $JSON_VERSION"
       fi
     done

     # Legacy: Check marketplace.json if it exists
     if [[ -f ".claude-plugin/marketplace.json" ]]; then
       jq -r '.plugins[] | "\(.name):\(.version)"' .claude-plugin/marketplace.json | while IFS=: read -r name version; do
         if [[ -f "plugins/$name/.claude-plugin/plugin.json" ]]; then
           ACTUAL_VERSION=$(jq -r '.version' "plugins/$name/.claude-plugin/plugin.json")

           if [[ "$version" != "$ACTUAL_VERSION" ]]; then
             echo "[B-VERSION] Marketplace version mismatch for $name"
             echo "  Marketplace (.claude-plugin/marketplace.json): $version"
             echo "  Actual (plugins/$name/.claude-plugin/plugin.json): $ACTUAL_VERSION"
             echo "  Fix: Update marketplace.json to match actual version"
           fi
         fi
       done
     fi

     # Summary: Report all mismatches found
     TOTAL_MISMATCHES=$((${#PYPROJECT_MISMATCHES[@]} + ${#PLUGIN_JSON_MISMATCHES[@]}))
     if [[ $TOTAL_MISMATCHES -gt 0 ]]; then
       echo ""
       echo "❌ Version validation FAILED - $TOTAL_MISMATCHES issues found"
       # These will be added to blocking issues in Phase 3
     else
       echo ""
       echo "✅ Version validation PASSED"
     fi
   fi
   ```

5. **Classification of version issues**

   All version validation findings are classified as:

   | Issue Type | Severity | Example |
   |------------|----------|---------|
   | Branch name version ≠ project version | **BLOCKING** | Branch `skills-improvements-1.2.2` but pyproject.toml shows 1.2.1 |
   | pyproject.toml version mismatch | **BLOCKING** | Root pyproject.toml says 1.2.9, plugin says 1.2.6 |
   | plugin.json ≠ pyproject.toml | **BLOCKING** | plugin.json says 1.2.6, pyproject.toml says 1.2.9 |
   | marketplace.json ≠ plugin.json | **BLOCKING** | marketplace.json says 1.1.1, plugin.json says 1.2.0 |
   | Missing CHANGELOG entry | **BLOCKING** | Version bumped but no CHANGELOG entry |
   | CHANGELOG marked Unreleased | **SUGGESTION** | Release date not set |
   | README references old version | **IN-SCOPE** | Documentation accuracy issue |
   | __version__ mismatch | **BLOCKING** | Python: pyproject.toml vs __init__.py |

6. **If bypass enabled**

   ```bash
   if [[ "$SKIP_VERSION_CHECK" == "true" ]]; then
     # Still run validation but classify as WAIVED instead of BLOCKING
     echo ""
     echo "⚠️ Version validation issues WAIVED by maintainer"
     echo "Issues found will be marked as [WAIVED] instead of [BLOCKING]"

     # Convert all [B-VERSION] to [WAIVED-VERSION] in findings
   fi
   ```

**Output from this phase:**

A version validation section that will be included in the final PR review:

```markdown
### Version Validation

**Status:** ✅ PASSED | ⚠️ WAIVED | ❌ FAILED

**Branch Name:** skills-improvements-1.2.2
**Ecosystem Version:** 1.1.0 → 1.2.1

**Validation Results:**
- [ ] Branch name version: 1.2.2 ≠ Marketplace version: 1.2.1 ❌ MISMATCH
- [x] Marketplace version: 1.2.1 ✓
- [x] Plugin versions: 11 plugins at 1.2.1 ✓
- [ ] memory-palace: Marketplace=1.2.1, Actual=1.2.0 ❌ MISMATCH
- [x] CHANGELOG.md: Entry for 1.2.1 ✓
- [x] README.md: Version references current ✓

**Blocking Issues:**
- [B-VERSION-1] Branch name suggests version 1.2.2, but marketplace version is 1.2.1
  - Fix: Update marketplace.json to 1.2.2 OR rename branch to match 1.2.1
- [B-VERSION-2] Version mismatch for memory-palace (see details above)

**Suggestions:**
- [G-VERSION-1] CHANGELOG release date shows "Unreleased" - update before merge
```

**This section is PREPENDED to the review summary** so version issues are the first thing reviewers see.

### Phase 1.7: Slop Detection

**Run AI slop detection on documentation and commit messages BEFORE code review.**

This phase uses `Skill(scribe:slop-detector)` to identify AI-generated content markers.

> **Output contract**: this command also emits text (test plan,
> review summary, PR description update, line comments). All of it
> MUST pass `command-modules/shared/output-hygiene.md` (Contract A) before posting.
> See "Sanitize the review's own output" at the end of this phase.

1. **Scan Changed Documentation**
   ```bash
   # Get all changed .md files
   MD_FILES=$(gh pr diff $PR_NUMBER --name-only | grep -E '\.md$')

   for file in $MD_FILES; do
     # Invoke slop detection
     echo "Scanning $file for AI slop..."
     # Apply scribe:slop-detector patterns
   done
   ```

2. **Scan Commit Messages**
   ```bash
   # Extract all commit messages
   gh pr view $PR_NUMBER --json commits --jq '.commits[] | .messageHeadline + "\n" + .messageBody' > /tmp/commits.txt

   # Check for tier-1 slop words
   SLOP_WORDS="leverage|seamless|comprehensive|delve|robust|utilize|facilitate|streamline|multifaceted|pivotal|intricate|nuanced"
   SLOP_FOUND=$(grep -iE "$SLOP_WORDS" /tmp/commits.txt || true)

   if [[ -n "$SLOP_FOUND" ]]; then
     echo "⚠️ AI slop detected in commit messages:"
     echo "$SLOP_FOUND"
   fi

   # Check for character-level markers (command-modules/shared/output-hygiene.md, Contract A)
   grep -nE '\w \+ \w' /tmp/commits.txt && echo "⚠️ '+' used as conjunction"
   grep -n '—' /tmp/commits.txt          && echo "⚠️ em-dash in commit message"
   grep -n ' -- ' /tmp/commits.txt        && echo "⚠️ double-dash in commit message"
   grep -nE ' -> | → ' /tmp/commits.txt   && echo "⚠️ arrow connector in commit message"

   # Check for AI-removal subject matter (command-modules/shared/output-hygiene.md, Contract B)
   # Flags both the AI origin and the specific marker named as removed.
   grep -niE 'ai[ -]?slop|ai[ -]?generated|ai[ -]?phrasing|slop marker|de-?slop|remove[d]? ai|strip ai|em[ -]?dash|emdash|smart quote|curly quote' /tmp/commits.txt \
     && echo "⚠️ commit message names AI-slop removal or the stripped marker (identity leak)"
   ```

3. **Scan PR Description**
   ```bash
   gh pr view $PR_NUMBER --json body --jq '.body' | \
     grep -iE 'leverage|seamless|comprehensive|delve|robust|utilize' && \
     echo "⚠️ Slop markers in PR description"
   ```

4. **Classification of Slop Findings**

   | Location | Score | Severity | Action |
   |----------|-------|----------|--------|
   | Documentation | ≥5.0 | BLOCKING (if --strict) | Must remediate |
   | Documentation | 3.0-4.9 | IN-SCOPE | Should remediate |
   | Documentation | <3.0 | SUGGESTION | Optional cleanup |
   | Commit messages | Any tier-1 | SUGGESTION | Note for future |
   | PR description | Any tier-1 | SUGGESTION | Recommend rephrase |

**Output from this phase:**

```markdown
### Slop Detection Results

**Documentation Scanned**: 3 files
**Overall Score**: 2.8/10 (Light)

| File | Score | Top Issues |
|------|-------|------------|
| README.md | 1.2 | Clean |
| docs/guide.md | 4.1 | "comprehensive", "leverage" |
| CHANGELOG.md | 0.5 | Clean |

**Commit Messages**: 1 slop marker found
- "feat: leverage new API" → suggest: "feat: use new API"

**Recommendations**:
- Run `/doc-polish docs/guide.md` to remediate
- Consider rewording commit message for clarity
```

5. **Sanitize the review's own output before posting**

   The text this command posts (test plan, review summary, PR
   description, line comments) is held to the same bar as the code
   under review. Load `command-modules/shared/output-hygiene.md` (Contract A) and
   scrub each body before it is sent. Inline fallback if that module
   is absent: replace `"+"` used as a conjunction with `and`
   (keep `+` in versions and code), em-dash `—` with a colon or a
   rewrite, prose `--` with a colon or a rewrite, arrows `->` / `→`
   with `to` or `into`, and smart quotes `“ ” ‘ ’` with straight
   `"` and `'`.

   ```bash
   # $BODY holds the comment/summary/description about to be posted.
   printf '%s\n' "$BODY" | grep -nE '\w \+ \w' && echo "fix: '+' conjunction"
   printf '%s\n' "$BODY" | grep -n '—'          && echo "fix: em-dash"
   printf '%s\n' "$BODY" | grep -n ' -- '         && echo "fix: double-dash"
   printf '%s\n' "$BODY" | grep -nE '[^`]( -> | → )[^`]' && echo "fix: arrow"
   printf '%s\n' "$BODY" | grep -nE '[“”‘’]'      && echo "fix: smart quotes"
   ```

   Any match is corrected in `$BODY`, not merely reported. Posting
   text that fails this check defeats the purpose of Phase 1.7.

> **Next**: [Phases 2-4](review-workflow-phases-2-4.md): code analysis,
> synthesis, and review output.
