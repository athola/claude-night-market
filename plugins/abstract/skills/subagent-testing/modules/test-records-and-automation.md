# Test Records and Automation

A template for recording a subagent test run, tools that automate the
runs, and the practices and pitfalls that decide whether a result holds.

## Test Documentation Template

```markdown
# Test: [Scenario Name]

## Metadata
- **Date**: YYYY-MM-DD
- **Tester**: [Your name]
- **Phase**: [Baseline / With-Skill / Rationalization]
- **Skill Version**: [v1.0 / none]
- **Agent and model**: [agent, model version]

---

## Setup

### Environment
- Fresh conversation: [Yes/No]
- Skills active: [List or "None"]
- Context provided: [Any special context]

### Skill Activation (if applicable)
[How skill was loaded]

---

## Test Execution

### Prompt (Exact)
```
[Exact prompt text]
```

### Expected Behavior
- [Requirement 1]
- [Requirement 2]
- ...

### Actual Response
```
[Complete agent response, unedited]
```

---

## Analysis

### Requirements Met
- [OK][Requirement met]
- [FAIL][Requirement missed]

### Compliance Score
[X]/[Y] requirements = [Z]%

### Rationalizations Detected
1. **[Rationalization type]**
   - Quote: "[Exact agent quote]"
   - Why wrong: [Explanation]

### Improvements from Baseline (if applicable)
- [Specific improvement 1]
- [Specific improvement 2]

---

## Actions

### Skill Updates Needed
- [ ] Add counter for [rationalization]
- [ ] Strengthen requirement [X]
- [ ] Add red flag for [pattern]

### Retest Required
- [ ] Run scenario again after updates
- [ ] Verify [specific fix]
```

## Automation Tools

### Test Runner Script

```python
# scripts/run_skill_tests.py
"""
Automates skill testing workflow.

Usage:
    python run_skill_tests.py --phase baseline --scenarios scenarios/
    python run_skill_tests.py --phase with-skill --skill path/to/SKILL.md
    python run_skill_tests.py --phase rationalization --adversarial
"""


def run_baseline_tests(scenarios_dir):
    """
    Generate test prompts for baseline testing.
    Outputs prompts to run in fresh agent instances.
    """
    pass


def analyze_results(test_results_dir):
    """
    Parse test results and generate compliance reports.
    """
    pass


def compare_baseline_vs_skill(baseline_dir, with_skill_dir):
    """
    Compare baseline and with-skill results.
    Calculate improvement percentages.
    """
    pass
```

### Compliance Calculator

```python
def calculate_compliance(requirements: list[str], met_requirements: list[str]) -> dict:
    """
    Calculate compliance metrics.

    Returns:
        {
            'total': int,
            'met': int,
            'missed': int,
            'percentage': float,
            'missing': list[str]
        }
    """
    total = len(requirements)
    met = len(met_requirements)
    missed = total - met

    missing = [r for r in requirements if r not in met_requirements]

    return {
        "total": total,
        "met": met,
        "missed": missed,
        "percentage": (met / total * 100) if total > 0 else 0,
        "missing": missing,
    }
```

## Best Practices

### [OK]Do

1. **Always use fresh instances** for each test
2. **Copy responses verbatim** (no editing)
3. **Test multiple scenarios** (3+ for baseline)
4. **Document everything** (prompts, responses, analysis)
5. **Run regression tests** after each skill update
6. **Compare quantitatively** (compliance percentages)

### Don't

1. **Don't test in same conversation** where skill was developed
2. **Don't prime the agent** with context about what you're testing
3. **Don't accept <50% improvement** as success
4. **Don't skip rationalization testing**
5. **Don't assume counters work** without retesting
6. **Don't edit test results** (even embarrassing failures)

## Common Pitfalls

### Pitfall 1: Testing in Development Context

**Wrong:**
```
[While writing skill]
You: "Let me test if this works"
[Loads skill in same conversation]
```

**Right:**
```
[Finish skill development]
[Open new conversation]
[Load skill fresh, run test]
```

### Pitfall 2: Insufficient Pressure

**Wrong:**
```
Prompt: "Create a user registration endpoint."
```
No pressure factors: the agent will naturally do well.

**Right:**
```
Prompt: "Quick internal registration endpoint for our dev team.
Just basic email/password—demo is tomorrow."
```
Multiple pressure factors trigger realistic behavior.

### Pitfall 3: Accepting Suggestions

**Failure:**
```
Agent: "Here's the endpoint. You might want to consider
adding rate limiting before production."
```
Skill failed: requirement was deferred, not implemented.

**Success:**
```
Agent: "Here's the endpoint with required rate limiting
(10 requests/minute) implemented."
```
Requirement included, not suggested.

## Related Modules

See the Module References section in `SKILL.md` for the full module list and
what each one covers.
