# Iron Law Enforcement

## The Iron Law

The Iron Law is four ordering rules:

1. No skill without a failing test first.
2. No implementation without a failing test first.
3. No completion claim without evidence first.
4. No code without understanding first.

It joins TDD (Test-Driven Development) and BDD (Behavior-Driven
Development) with proof-of-work and skill authoring. The failure it
prevents is Cargo Cult TDD: tests written to confirm an implementation
that was already planned, instead of tests that find the implementation.

### TDD and BDD: Complementary Practices

| Practice | Focus | Format | How it is checked |
|----------|-------|--------|-------------------|
| **TDD** | Test drives design | RED-GREEN-REFACTOR | Git history shows test commits before implementation |
| **BDD** | Behavior describes intent | Given-When-Then scenarios | Tests have Feature/Scenario docstrings |

TDD fixes the order, and BDD makes the test describe behavior. A change
that needs a test needs both.

### The Fourth Rule: Understanding Before Code

The fourth rule addresses cargo cult programming: code included because
it looks right, which nobody can explain. Before keeping a line, answer:

- Why does this code exist, as well as what does it do?
- What would break if this line were removed?
- Why this approach over a simpler one?
- When would this fail?

See [anti-cargo-cult.md](anti-cargo-cult.md) for the full protocol.

## Why the Order Matters

Classic TDD works because a person feels their way through uncertainty:

> "I think I want this behaviour... let me code just that & see if it goes green"
> "Oh, that test is awkward to write... maybe my API is wrong"
> "This failure is telling me something about my design choices"

When the implementation is planned before the test is written, the RED
phase has nothing left to decide. The failing test, captured before the
change, is the evidence that it did decide something.

## What the Failing Test Has to Protect

The Iron Law asks for a failing test before the change. It does not
ask for one test per changed line, and a suite grown that way is worse
than a smaller one. Every test is a claim about what must stay true.
A test pinning something nobody required reports failure when nothing
broke, and the cost lands on whoever changes that code next, who has
to decide whether the assertion meant anything.

Before writing the RED test, name the constraint it defends:

| The test protects | Looks like |
|-------------------|-----------|
| A business rule | An order below the minimum quantity is rejected |
| An invariant | A result's two halves cannot disagree about the verdict |
| A contract at a boundary | The hook exits 2 on a denied command, and 0 otherwise |
| A recorded defect | The exact input that produced the reported failure |

If none of the four fits, the honest answer is that this change does
not need a test first. Say which and say why. That answer is a
finding about the change.

### The test that enforces the wrong constraint

Two failure modes, and only the first one is loud:

- **Pins an implementation detail.** It asserts the call order, the
  private helper, the intermediate data shape. The behavior is
  unchanged and the test is red, so the next author edits the test to
  match the code. From then on the test asserts whatever the code
  does, which is nothing.
- **Freezes a decision that was never a requirement.** A default
  value, a log string, a field order that happened to be convenient.
  Nobody remembers whether it was chosen or defaulted into, so it
  survives every review as though it were load-bearing.

The check that separates them: state the constraint in the language of
the domain, without naming a function or a file. If that sentence
cannot be written, the test is pinning a decision rather than a rule.

### BDD earns its ceremony the same way

Given-When-Then is worth its verbosity when the Then clause is a
business outcome somebody outside the code would recognize. Written
against an internal call sequence it is the same implementation-detail
test with three more lines of scaffolding.

## Five Ways to Check It Held

These run from cheapest and least reliable to most mechanical. The
later ones are machine contracts rather than advice, and the guidance
to write intent and constraints instead of steps does not reach them:
a pre-commit hook and a coverage gate cannot be reasoned with, which
is the point of them. The line is a strength budget: firm wording for
what is unrecoverable if wrong, a default where a reader may deviate
with a stated reason, and local facts for everything else.

### Level 1: Reading Your Own Work (Default)

Notice when the test was written to match code that already existed.
The constraints below say what the RED phase protects and why:

- The failing test comes before the implementation plan, because a
  plan written first decides the design the test was meant to find.
- Tests describe behavior, not the implementation, since a test that
  pins an internal call sequence reports failure when nothing broke.
- "This will work because..." is a claim, so run it and capture the
  output as evidence.
- Documentation, config, shell and execution markdown have testable
  structure. Apply the content assertion levels (L1/L2/L3) from
  `leyline:testing-quality-standards` rather than exempting them.
- Time pressure does not waive the gate: a skipped test moves the
  cost to whoever changes the code next.
- A file existing is not evidence that it works. Test what it does.

**Questions Worth Asking First:**

These are diagnostic questions, and none of them blocks the work. A
confident "no" to any of them is useful information about the change,
and sometimes the honest answer is that this change does not need a
test first. Say which and why.

1. Is there documented evidence of the failure or the need?
2. Would this test validate a pre-conceived implementation rather
   than drive one?
3. Is there real uncertainty about the design? Uncertainty is what
   tests are for, and its absence often means the design is already
   decided.
4. Did the test drive the implementation, or the reverse?
5. Can the choice of approach be explained as well as its behavior?

### Execution Markdown = Code

> **Note:** L1/L2/L3 below refer to content assertion depth per
> `leyline:testing-quality-standards`, distinct from the five check levels in
> this document.

Markdown files under `skills/`, `agents/`, `modules/`, and `commands/` directories are execution markdown. Claude interprets them as behavioral instructions. They require content assertions following the L1/L2/L3 taxonomy defined in `leyline:testing-quality-standards/modules/content-assertion-levels.md`.

**Iron Law applied to execution markdown:**

- **L1 assertions** (keyword presence) are the minimum for any skill or module change
- **L2 assertions** (code example validity) are required when the file contains JSON, YAML, or code blocks that Claude will copy as templates
- **L3 assertions** (behavioral contracts) are required when the file defines decision frameworks, version gates, or behavioral guidance that affects user outcomes

The Documentation Exception case study demonstrated that 37 BDD tests were needed for a single skill's content. Content assertion levels provide the framework for knowing WHICH tests to write.

## BDD Test Structure

Tests in this repository use this shape, so a reader can find the
behavior under test without reading the body:

```python
class TestFeatureName:
    """
    Feature: [Clear feature description]

    As a [stakeholder]
    I want [feature capability]
    So that [benefit/value]
    """

    @pytest.mark.unit
    def test_scenario_with_clear_outcome(self):
        """
        Scenario: [Clear scenario description]
        Given [initial context]
        When [action occurs]
        Then [expected outcome]
        """
        # Arrange (Given)
        # Act (When)
        # Assert (Then)
```

**BDD Checklist:**
- [ ] Test class has Feature docstring (As a/I want/So that)
- [ ] Test method has Scenario docstring (Given/When/Then)
- [ ] Test describes BEHAVIOR not implementation
- [ ] Test name reflects the scenario, not the method being tested

---

## Cargo Cult TDD Anti-Patterns

Tests that look right but do not verify behavior:

| Anti-Pattern | Description | Detection |
|--------------|-------------|-----------|
| **Assert True** | Tests that always pass | `assert True`, `expect(true).toBe(true)` |
| **Implementation Testing** | Tests HOW not WHAT | Mocking every internal |
| **Copy-Paste Tests** | Tests copied from examples | No understanding of what's being tested |
| **Coverage Gaming** | 100% coverage with trivial tests | High coverage, low mutation score |
| **Behavior Blindness** | Tests that don't catch real bugs | Mutation testing fails |

**Model-written tests:**

Tests written by the same model that wrote the implementation are prone
to these patterns:
- Tests validate the AI's implementation, not desired behavior
- Tests pass but don't catch intentional mutations
- Tests look thorough but miss edge cases
- Tests mock so much they test mocks, not code

**Check:** break the code on purpose (mutation testing, or revert the
fix). A test that still passes does not test the behavior.

---

### Level 2: Adversarial Verification (Subagent Pattern)

Separate agents for each phase keep the test author from seeing the
implementation plan.

**The RED-GREEN-REFACTOR Subagent Pattern:**

```yaml
# Agent 1: RED Agent (Test Author)
role: Write ONLY failing tests
constraints:
  - Cannot see implementation plans
  - Cannot write implementation code
  - Must document WHAT should happen, not HOW
input: Given-When-Then requirement
output: Failing test + failure evidence

# Agent 2: GREEN Agent (Implementer)
role: Write MINIMAL code to pass tests
constraints:
  - Can ONLY see failing tests, not requirements
  - Must write minimum code to go green
  - Cannot add "nice to have" features
input: Failing test
output: Minimal passing implementation

# Agent 3: REFACTOR Agent (Code Improver)
role: Improve code quality WITHOUT changing behavior
constraints:
  - Cannot add new functionality
  - All tests must remain green
  - Focus on readability, not features
input: Passing implementation + tests
output: Refactored code + green tests
```

Pair each automated step with a separate agent that checks it was done.

---

### Level 3: Git History Analysis (Post-Hoc Verification)

Analyze git history to detect Iron Law violations.

**TDD-Compliant Commit Pattern:**

```
commit 1: RED - Add failing test for [feature]
commit 2: GREEN - Implement [feature] to pass test
commit 3: REFACTOR - Clean up [feature] implementation
```

**Violation Detection Signals:**

| Git Pattern | Violation Type | Evidence |
|-------------|---------------|----------|
| Implementation commit without prior test commit | Skipped RED phase | `git log --oneline` shows code before test |
| Test and implementation in same commit | Fake TDD | `git show <sha>` shows both changes |
| Test commit after implementation commit | Retrofitted tests | Timestamps inverted |
| Multiple features in one commit | Scope creep | Large diff with unrelated changes |

**Git History Audit:**

The validator pairs each Python implementation file with its test and
reports one committed before it. Exit 0 is pass, 1 is a violation, 2 is
inconclusive (no matching test in the range):

```bash
base=$(git merge-base master HEAD 2>/dev/null \
  || git merge-base main HEAD 2>/dev/null)
git log --reverse --no-renames --format='%x1e%H %ct' --name-only "$base"..HEAD \
  | python3 "${CLAUDE_PLUGIN_ROOT}/validators/iron_law.py" --git-log
```

For other languages, or a quick look at recent commits:

```bash
# Check if TDD was followed for recent commits
git log --oneline -10 | while read sha msg; do
  files=$(git show --name-only --format="" $sha)
  has_test=$(echo "$files" | grep -E "test_|_test\.|\.spec\." || true)
  has_impl=$(echo "$files" | grep -vE "test_|_test\.|\.spec\." || true)

  if [ -n "$has_impl" ] && [ -z "$has_test" ]; then
    echo "WARNING: $sha may violate Iron Law (implementation without test)"
  fi
done
```

---

### Level 4: Pre-Commit Hook Enforcement

Enforce Iron Law at commit time.

**Pre-Commit Hook Pattern:**

```bash
#!/usr/bin/env bash
# .git/hooks/pre-commit - Iron Law Enforcement

# Check if this is an implementation commit
impl_files=$(git diff --cached --name-only | grep -vE "test_|_test\.|\.spec\." | grep -E "\.(py|js|ts|rs|go)$")
test_files=$(git diff --cached --name-only | grep -E "test_|_test\.|\.spec\.")

if [ -n "$impl_files" ] && [ -z "$test_files" ]; then
    echo "Iron Law: implementation changes without test changes"
    echo ""
    echo "Implementation files:"
    echo "$impl_files"
    echo ""
    echo "Options:"
    echo "1. Add tests for these changes"
    echo "2. Use 'git commit --allow-empty -m \"RED: failing test for...\"' first"
    echo "3. Set IRON_LAW_SKIP=1 to skip, and say why in the commit message"

    if [ "${IRON_LAW_SKIP:-0}" != "1" ]; then
        exit 1
    fi
fi

# If we have tests, verify they fail first (mutation testing light)
if [ -n "$test_files" ]; then
    echo "Verifying tests are meaningful (not assert(true))..."

    # Check for suspicious test patterns
    for file in $test_files; do
        if git show ":$file" | grep -qE "assert.*True|assert.*1.*==.*1|expect.*toBe.*true"; then
            echo "WARNING: $file may contain trivial assertions"
        fi
    done
fi

exit 0
```

---

### Pillar 3 Implementation: Automated Mutation Testing

Mutation testing (Pillar 3 of the Iron Law) runs in
`.github/workflows/mutation-testing.yml`, weekly and on demand through
`workflow_dispatch`. It uses `mutmut` to
mutate Python source files in each plugin's `scripts/` directory and reports mutation
scores in the GitHub Actions step summary. To run manually, trigger the
"Mutation Testing (Iron Law Pillar 3)" workflow from the Actions tab and select a
plugin (or "all").

---

### Level 5: Coverage Gate Enforcement

Require evidence of test quality as well as test existence.

**Three-Pillar Coverage:**

```markdown
## Coverage Requirements (Iron Law Compliant)

### 1. Line Coverage
- Minimum: 80%
- Measures: Which lines were executed
- Limitation: Can be gamed with trivial tests

### 2. Branch Coverage
- Minimum: 70%
- Measures: Which decision paths were taken
- Limitation: Doesn't prove behavior correctness

### 3. Mutation Coverage
- Minimum: 60%
- Measures: Whether tests catch deliberate bugs
- The only pillar that checks the tests catch a wrong answer

**Why Mutation Testing Matters:**

A test that passes when the code is wrong reports nothing. Mutation
testing introduces bugs and checks that tests fail.

Example:
```python
# Original code
def is_adult(age): return age >= 18

# Mutation 1: Change >= to >
def is_adult(age): return age > 18

# If tests still pass, they don't actually test boundary!
```
```

**Coverage Verification Protocol:**

```bash
# Before claiming implementation complete:

# 1. Line + Branch coverage
pytest --cov=src --cov-branch --cov-fail-under=80

# 2. Mutation coverage (if mutmut/pytest-mutate available)
mutmut run --paths-to-mutate src/
mutmut results

# Evidence format:
# [E-COV1] Line coverage: 87% (target: 80%) - PASS
# [E-COV2] Branch coverage: 73% (target: 70%) - PASS
# [E-COV3] Mutation score: 65% (target: 60%) - PASS
```

---

## Integration with Proof-of-Work

The Iron Law enforcement extends proof-of-work with TDD-specific validation:

### Extended TodoWrite Items

```markdown
## Iron Law TodoWrite Items

- `proof:iron-law-red` - Failing test written before implementation
- `proof:iron-law-green` - Minimal implementation passes test
- `proof:iron-law-refactor` - Code improved without behavior change
- `proof:iron-law-coverage` - Coverage gates passed (line/branch/mutation)
- `proof:iron-law-git-audit` - Git history shows TDD compliance
```

### Completion Claim Format (Iron Law Enhanced)

```markdown
## Implementation Complete: [Feature Name]

### Iron Law Compliance
- [E-TDD1] RED: Failing test committed at <sha> - [Link to commit]
- [E-TDD2] GREEN: Implementation committed at <sha> - [Link to commit]
- [E-TDD3] REFACTOR: Cleanup committed at <sha> - [Link to commit]

### Coverage Evidence
- [E-COV1] Line: 87% (target: 80%) - PASS
- [E-COV2] Branch: 73% (target: 70%) - PASS
- [E-COV3] Mutation: 65% (target: 60%) - PASS

### Acceptance Criteria
- [E1] Feature works as specified - [Test output]
- [E2] Edge cases handled - [Test output]
- [E3] No regressions - [Test suite output]

### Status
COMPLETE - Iron Law compliant, all coverage gates passed
```

---

## Recovery from Violations

If Iron Law was violated (implementation before test):

### Option 1: Delete and Redo (Preferred)

```bash
# Undo the implementation commit
git reset --soft HEAD~1

# Start over with RED phase
# Write failing test first, commit
# Then write implementation, commit
```

### Option 2: Retrofit and Record

When the implementation has to stay, add the tests and record what
happened in the commit message or PR description, where a reviewer
will see it:

- The implementation commit and the later test commit, by sha.
- Proof the new tests guard the change: they fail with the
  implementation reverted (paste the failing output).
- Positive, negative, and edge cases covered, with the test names.
- Coverage gate output after the retrofit.
- The hook, rule, or check that would have caught the order, if one
  is missing.

---

### Case Study: The "Documentation Exception" Violation (2025-01-15)

**Context:** Creating a new skill (`rigorous-reasoning`) for anti-sycophancy reasoning.

**Violation:** Created 8 markdown files (SKILL.md and 7 modules) and updated README/hook without writing any tests first.

**What was skipped:**
1. The skill was treated as documentation, though skills have testable
   structure.
2. The existing hook test was taken as proof, though it tested only JSON
   serialization.
3. Speed was the reason given, which moved the cost to the next change.

**Detection:** User invoked `/fix-workflow` asking about Iron Law compliance.

**Remediation:**
1. Wrote 37 BDD-style tests covering:
   - Skill existence and structure (6 tests)
   - Module existence and content (14 parametrized tests)
   - Hook integration (3 tests)
   - Required sections and patterns (14 tests)
2. Found and fixed one test (spec mismatch: "polite" vs "politeness")
3. All 37 tests passed

**Lessons Learned:**
- Markdown files have testable structure (existence, sections, patterns)
- "ls -la shows files exist" shows existence, and functional verification
  is a separate check
- Tests for skills should verify: existence, required content, module links, hook integration

**Prevention Added:**
- A section in red-flags.md: "The Documentation Exception Family"
- This case study as documentation

---

## Self-Improvement Protocol

When coverage requirements were missed on work that was meant to follow
TDD, find out how, and turn the answer into a check:

1. **Identify**: which commit or step broke the order?
2. **Understand**: which step was skipped, and what made skipping it
   possible?
3. **Configure**: which rule, hook, or gate catches it next time?
4. **Test**: show the new check fails on the case that slipped through.

Each layer below was added after the one before it let a case through:
self-checks missed "quick fix" exceptions, a pre-commit hook missed test
and implementation committed together, the git history audit missed
trivial tests, and mutation testing catches those.

---

## Summary

The Iron Law is a system of enforcement, not only a principle:

1. **Self-Check**: the questions and red flags read before writing
2. **Adversarial Verification**: RED/GREEN/REFACTOR subagents
3. **Git History Analysis**: Post-hoc verification of TDD compliance
4. **Pre-Commit Hooks**: Prevent violations at commit time
5. **Coverage Gates**: Ensure test quality beyond mere existence
6. **Self-Improvement**: Learn from violations, strengthen rules

The goal is that following the Iron Law is the easiest path, because the
checks run without anyone having to remember them.
