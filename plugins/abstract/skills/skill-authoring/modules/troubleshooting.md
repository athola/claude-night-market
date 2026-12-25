# Skill-Authoring Troubleshooting

Common failures when authoring skills, with diagnosis steps and
fixes. Use this module when a skill you wrote does not behave
the way the test corpus says it should. Each section names a
symptom, lists the likely causes in order of frequency, and
gives the fix.

## Symptom: skill does not appear in `/skills`

The skill is on disk but the harness does not list it.

### Likely causes

1. **Frontmatter syntax error**. YAML is strict about colons
   and quoting. A description containing an unquoted colon
   (`description: Use when: X`) fails to parse on Claude Code
   before 2.1.69 and may fail in other agents' parsers.
2. **Missing `description:` field**. Before 2.1.69, skills
   without a description were silently excluded from the list.
3. **Wrong filename**. The file must be named exactly
   `SKILL.md` (case-sensitive). `Skill.md` or `skill.md` will
   not load.
4. **Plugin not installed**. The skill is in a plugin that has
   not been loaded into the harness.

### Diagnosis

```bash
# Verify the file exists with the exact name
ls plugins/<plugin>/skills/<skill>/SKILL.md

# Validate the frontmatter parses
python plugins/abstract/scripts/skill_validator.py \
  plugins/<plugin>/skills/<skill>/SKILL.md

# Claude Code: check the harness sees the plugin
ls ~/.claude/plugins/ 2>/dev/null
```

### Fix

If the description contains a colon, quote the value:

```yaml
description: 'Audit hooks. Use when: reviewing PRs.'
```

If the field is missing, add one. If the filename is wrong,
rename to `SKILL.md` exactly.

## Symptom: skill appears but never activates

The skill is listed (in Claude Code, under `/skills`) but the
agent never loads it for relevant prompts.

### Likely causes

1. **Description too generic**. "Helps with development"
   matches everything and ranks below skills with specific
   triggers.
2. **Description missing the trigger phrase**. The user says
   "review my PR" but the description says "evaluates code
   changes." Semantic match is weaker than verbatim match.
3. **Competing skill outranks it**. Another skill has a more
   specific description for the same trigger.
4. **`paths:` glob excludes the conversation**. If the skill
   has a path filter, it only activates when the conversation
   touches matching files.

### Diagnosis

In a fresh session, type the prompt that should activate the
skill, then run `/skills` to see which skills loaded and in
what rank order. If the target skill is absent or low-ranked,
the description does not match the prompt.

```bash
# Compare the description to the prompt
head -5 plugins/<plugin>/skills/<skill>/SKILL.md
```

### Fix

Rewrite the description to lead with the action and the
trigger phrase the user would actually use:

```yaml
description: 'Review pull requests with line comments and
  scope checks. Use when reviewing PRs or MRs.'
```

If a competing skill outranks it, either narrow the competing
skill's description or merge the two skills if they overlap
substantively. The formula is in the description-writing module listed
in `SKILL.md`.

## Symptom: skill loads but the agent ignores its content

The skill activates but the response does not follow the
skill's guidance.

### Likely causes

1. **Skill is too long**. SKILL.md over 500 lines forces
   the agent to summarize, dropping requirements.
2. **Requirements buried**. Critical requirements appear
   below 200 lines of preamble.
3. **Strength mismatch**. A constraint that is genuinely
   unrecoverable is phrased as a suggestion, or a defensible
   default is phrased as an order.
4. **Missing context**. The skill states a rule without the
   local fact that makes it the right rule here, so a session
   that meets a situation the author did not imagine has
   nothing to reason from.

### Diagnosis

Check the line count and the placement of the most important
requirement:

```bash
wc -l plugins/<plugin>/skills/<skill>/SKILL.md
rg -n '^## ' plugins/<plugin>/skills/<skill>/SKILL.md
```

If the requirement is below line 200, move it up. If
SKILL.md exceeds 500 lines, move detail to modules.

### Fix

Match each statement to what it is. The persuasion-principles
module carries the strength budget: invariant for the
unrecoverable, default for this repository's pick among
defensible options, map for everything else. Most content
belongs in the third row, and raising everything to "must"
costs accuracy in exactly the situations the author did not
anticipate.

The older advice here was to escalate phrasing until the model
complied. `../../../shared-modules/skill-selection-judgment.md`
records why it was retired: compliance and correctness are
different measurements, and phrasing tuned to defeat a session's
judgment defeats it when that judgment was the better one.

If the skill is too long, split using the patterns in the
progressive-disclosure module.

## Symptom: skill works in tests, fails in production

Test scenarios pass but real users report the skill misfires
or gets bypassed.

### Likely causes

1. **Test scenarios were sanitized**. The author tested with
   "create a user endpoint" but real users say "quick login
   for the prototype." The pressure phrasing matters.
2. **Test ran on a different model**. RED on a mid-tier
   model, GREEN on a frontier one (Sonnet and Opus, with
   Claude). The model difference, not the skill, fixed the
   failure.
3. **Test ran in the same conversation**. Priming bias.
4. **Real prompts mix domains**. A request that combines
   security and refactoring activates two skills with
   conflicting advice.

### Diagnosis

Pull a real user transcript where the skill failed. Run that
exact prompt through a fresh subagent on the same model the
user was using. If the skill fails, the test corpus is not
representative.

### Fix

Add the real prompt to the test corpus. If multiple skills
conflict, the multi-skill coordination pattern is in the
advanced-patterns module listed in `SKILL.md`. If model dependence is
the cause,
re-run RED/GREEN/REFACTOR on the production model.

## Symptom: module references broken

`SKILL.md` links to `modules/<example>.md` but the link does
not resolve when the user follows it.

### Likely causes

1. **Path typo**. `modules/<name>.md` vs `Modules/<name>.md`
   vs `module/<name>.md`.
2. **File not committed**. Module exists locally but not in
   the branch the user installed.
3. **Cross-skill reference uses wrong syntax**. The skill
   uses `../other-skill/modules/x.md` and the consuming
   harness does not support relative paths.

### Diagnosis

```bash
# List declared modules from frontmatter and verify each exists
rg '^- modules/' plugins/<plugin>/skills/<skill>/SKILL.md

for m in $(rg '^- modules/' \
  plugins/<plugin>/skills/<skill>/SKILL.md | \
  awk '{print $2}'); do
  ls plugins/<plugin>/skills/<skill>/$m \
    || echo "MISSING: $m"
done
```

### Fix

Correct the path. For cross-skill references, use the
`Skill(plugin:skill)` form rather than relative file paths.
The form resolves through the harness regardless of install
location.

## Symptom: skill produces hallucinated content

The skill instructs the agent to cite a file or run a command,
but the agent makes up plausible-looking outputs.

### Likely causes

1. **Skill cites paths that no longer exist**. The author
   wrote against an old codebase layout.
2. **Skill instructs the agent to run a command without
   capturing output**. The agent infers what the output would
   have been.
3. **No verification step**. The skill produces an artifact
   without checking it.

### Diagnosis

Verify every `Read`, `Bash`, and `rg` command in the skill
points at a real file or runs against real state:

```bash
rg -n '`[A-Za-z0-9_./-]+\.(py|md|sh|json)`' \
  plugins/<plugin>/skills/<skill>/SKILL.md \
  plugins/<plugin>/skills/<skill>/modules/*.md
```

For each cited path, run `ls` to confirm it exists.

### Fix

Replace stale paths with current ones. Add a verification
step at the end of the skill that runs the cited commands
and checks their output. The "surface, stop, ask" pattern is in the
error-handling module listed in `SKILL.md`.

## Symptom: skill is very large and slow to maintain

Every edit to the skill requires reading the whole file, and
small changes regress unrelated sections.

### Likely causes

1. SKILL.md grew past 500 lines.
2. A single module covers multiple topics.
3. Examples were appended over time without restructure.

### Fix

Split. The progressive-disclosure module listed in `SKILL.md`
specifies the rule: SKILL.md under 500 lines, modules 200-400 lines,
references one level deep. Run the analyzer:

```bash
python plugins/abstract/scripts/skill_analyzer.py \
  plugins/<plugin>/skills/<skill>/SKILL.md
```

The analyzer produces split recommendations.

## Anti-patterns

| Anti-pattern | Better approach |
|--------------|-----------------|
| Adding a "troubleshooting" section to every module | Centralize here |
| Asking the user to debug the skill themselves | Diagnose first |
| Bumping the version on every fix without a test | Add a test, then bump |
| Catching all skill bugs with a "see also" link | Diagnose the cause |

## Verification

Most of the symptoms above can be caught before merge:

```bash
# Run the full skill audit
python plugins/abstract/scripts/skills_auditor.py \
  plugins/<plugin>/skills/<skill>

# Check compliance
python plugins/abstract/scripts/compliance_checker.py \
  plugins/<plugin>/skills/<skill>

# Estimate tokens
python plugins/abstract/scripts/skill_analyzer.py \
  plugins/<plugin>/skills/<skill>/SKILL.md
```

If any check fails, fix before merging. The deployment checklist
listed in `SKILL.md` gates merge on these results.

Cross-reference: see `Skill(abstract:skills-eval-playbook)` for the
auditing framework that detects most of these issues at scale.
`SKILL.md` lists this skill's validation module for pre-merge
structural checks.
