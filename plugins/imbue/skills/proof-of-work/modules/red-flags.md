# Claims That Need a Check

Some claims are usually written before the check that would back them.
Each family below lists those claims and the check that turns one into
evidence. A claim that is already backed by output from this session
needs nothing more.

## The "Should Work" Family

An assumption standing in for a test run.

| Claim | Check that backs it |
|-------|---------------------|
| "This should work" | Run it and cite the output |
| "Just restart and it will work" | Restart, then show the before and after |
| "This looks correct" | Parse it, load it, and exercise it |

**Example** ("This should work"):

```markdown
Verifying the configuration:

[Evidence E1] Testing cclsp startup:
$ CCLSP_CONFIG_PATH=config.json npx cclsp@latest
Error: <actual error message>

Result: FAIL - Discovered issue - config path not recognized
```

## The "Installation" Family

Installed and functional are different states.

| Claim | Check that backs it |
|-------|---------------------|
| "X is installed" | It executes, responds, and reports the expected version |
| "Dependencies are satisfied" | Peer dependencies, version compatibility, and platform checked at runtime, not only in requirements.txt |

**Example** ("X is installed"):

```markdown
Verifying pylsp installation:

[E1] Binary exists: $ ls -la /usr/local/bin/pylsp - PASS
[E2] Responds: $ pylsp --help - PASS
[E3] Version: $ pylsp --version - PASS (v1.9.0)
[E4] Smoke test: $ echo 'print("test")' | pylsp stdin - PASS

Conclusion: pylsp is installed AND functional.
```

## The "Configuration" Family

Valid syntax and correct semantics are different states.

| Claim | Check that backs it |
|-------|---------------------|
| "Environment variable is set" | Set and exported in the process that reads it, not only in the current shell |
| "Config file is valid" | Schema valid, paths exist, commands are on PATH |

## The "Research" Family

Documentation describes intent for some version.

| Claim | Check that backs it |
|-------|---------------------|
| "According to the docs..." | The installed version, its changelog, and known issues |
| "This is the recommended approach" | Who recommends it, and a test in this environment |

**Example** ("According to the docs..."):

```markdown
Documentation verification:

[E1] Docs state: "LSP tools available in Claude Code 2.0.74+"
[E2] Version check: $ claude --version - Result: 2.0.76
[E3] Known issues: Issue #14803 - LSP broken in 2.0.69-2.0.76
[E4] Changelog: No fix mentioned in 2.0.76

Conclusion: Docs correct but current version has regression.
```

## The "Completion" Family

Written code and working code are different states.

| Claim | Check that backs it |
|-------|---------------------|
| "I've finished implementing X" | It compiles, tests pass, and each acceptance criterion is shown |
| "The setup is complete" | An end-to-end run, each component verified, blockers named |

**Example** ("The setup is complete"):

```markdown
Setup validation:

[E1] Components: pylsp PASS, cclsp PASS, MCP config PASS
[E2] Integration: cclsp starts PASS, servers connect PARTIAL,
     LSP tools FAIL
[E3] Blocker: Issue #14803 - LSP broken in 2.0.76

Status: BLOCKED - Setup complete but unusable due to upstream bug
Next steps: Downgrade to 2.0.67 OR wait for fix
```

## The "Documentation Exception" Family

Markdown and config files have testable structure, so they get tests.

| Claim | Check that backs it |
|-------|---------------------|
| "Skills are just documentation" | Tests for existence, required sections, module references, and hook integration |
| "It's just configuration" | The file parses, carries the expected content, and handles edge cases |
| "The user wanted it fast" | The tests still run first: writing them early is where design issues show |

### Execution markdown is code

Markdown files under `skills/`, `agents/`, `modules/`, and `commands/`
directories are execution markdown: the agent reads them as behavioral
instructions. They take content assertions from the L1/L2/L3 taxonomy
in `leyline:testing-quality-standards/modules/content-assertion-levels.md`.
These levels measure assertion depth, and are unrelated to the five
check levels in [iron-law-enforcement.md](iron-law-enforcement.md).

- **L1 assertions** (keyword presence) are the minimum for any skill or
  module change.
- **L2 assertions** (code example validity) are required when the file
  contains JSON, YAML, or code blocks that the agent will copy as
  templates.
- **L3 assertions** (behavioral contracts) are required when the file
  defines decision frameworks, version gates, or behavioral guidance
  that affects user outcomes.

The case study below needed 37 BDD tests for a single skill's content.
The assertion levels say which of those tests to write.

### Case study: The "Documentation Exception" Violation (2025-01-15)

**Context:** Creating a new skill (`rigorous-reasoning`) for
anti-sycophancy reasoning.

**Violation:** Created 8 markdown files (SKILL.md and 7 modules) and
updated README/hook without writing any tests first.

**What was skipped:**

1. The skill was treated as documentation, though skills have testable
   structure.
2. The existing hook test was taken as proof, though it tested only JSON
   serialization.
3. Speed was the reason given, which moved the cost to the next change.

**Detection:** User invoked `/fix-workflow` asking about Iron Law
compliance.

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
- Tests for skills should verify: existence, required content, module
  links, hook integration

**Prevention Added:** the "Documentation Exception" family above, and
this case study.

## The Cargo Cult Family

Code or patterns adopted without being explained.

| Claim | Check that backs it |
|-------|---------------------|
| "The AI suggested this approach" | You can explain why, and a simpler alternative was considered |
| "This is how [big company] does it" | Your scale, team size, and problems match theirs |
| "It's a best practice" | Best for which goal, recommended by whom, in which context |
| "Just copy this snippet" (from a tutorial or Stack Overflow) | You can explain each part, modify it, and say when it fails |
| "Make it production-ready" | The specific requirements, who defined them, and how they are verified |

## Questions Before a Completion Claim

1. Did I run the command, and is its output in the reply?
2. Did I test in the target environment?
3. Did I check known issues for this version?
4. Can the user reproduce the validation from the commands given?
5. Is any step an assumption (a restart, a reload) with no before and
   after evidence?

## When a Claim Turns Out Unbacked

1. Hold the completion claim.
2. Run the validation.
3. Capture the output as evidence.
4. Replace the claim with what the evidence shows, including FAIL or
   BLOCKED.

## Cargo Cult Summary

The cargo cult error is shipping code or patterns you cannot explain.
The test is whether you could explain it to someone else and say when
it fails. See [anti-cargo-cult.md](anti-cargo-cult.md) for the full
understanding verification protocol.
