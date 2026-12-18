# Anti-Cargo-Cult Reasoning

Understanding verification for code that was copied or generated rather
than reasoned out. Other imbue skills point here when they need the
check.

## The Cargo Cult Problem

**Definition:** cargo cult programming is including code, patterns, or
practices that serve no understood purpose: code that looks right but
nobody can explain why it works.

**Why generated code makes it worse:** generated code is syntactically
correct and arrives with a confident explanation, so unexamined adoption
is faster and more convincing than copying from a forum ever was.

**The cost:** code you do not understand is code you cannot debug when it
fails.

## Understanding Verification Protocol

Before accepting an implementation that was generated or copied, answer
these questions:

### The Five Whys of Understanding

| Question | What a complete answer names |
|----------|------------------------------|
| **Why does this approach work?** | The mechanism, not its source ("best practice", "the AI suggested it") |
| **Why this pattern over alternatives?** | At least one alternative and the trade-off that ruled it out |
| **What breaks if we change X?** | The constraint X satisfies |
| **How does this interact with existing code?** | The callers and shared state it touches |
| **When would this approach fail?** | An input or condition where it stops working |

### Understanding Checklist

Before claiming understanding of any code:

```markdown
## Understanding Verification

- [ ] Can explain WHY each line exists (not just WHAT it does)
- [ ] Can predict what happens if key lines are removed
- [ ] Can describe failure modes and edge cases
- [ ] Can explain trade-offs vs. alternative approaches
- [ ] Can modify the code without copy-pasting more examples
```

## Cargo Cult Red Flags

### Code-Level Red Flags

| Pattern | Cargo Cult Indicator | Next step |
|---------|---------------------|-----------------|
| "Just copy this snippet" | No understanding verification | Apply Five Whys |
| Configuration you don't understand | Ritualistic inclusion | Research or remove |
| Multiple redundant dependencies | "More must be better" | Audit and justify each |
| Enterprise patterns in simple apps | Complexity theater | Apply YAGNI |
| "Make it production-ready" | Buzzword-driven development | Define specific requirements |

### Thought-Level Red Flags

An appeal to authority or popularity replaces a reason. Adopt the
pattern once the reason is found and it applies to this context:

- "The AI said this is correct": AI output sounds confident whether
  or not it is right, so verify it independently.
- "This is how [big company] does it": their constraints differ, so
  evaluate the choice against this project's.
- "It's a best practice": name the specific benefit and who it is
  best for, since a practice is best only under its conditions.
- "Modern applications have this": novelty is not a need. Identify
  the concrete one.
- "I found this on Stack Overflow": a popular answer solved someone
  else's problem. Understand it before adopting it.

### AI-Specific Red Flags

| AI Output Pattern | Risk | Mitigation |
|-------------------|------|------------|
| Confident explanation without qualification | Hallucinated certainty | Cross-reference docs |
| "This is the standard way" | Pattern imitation | Ask for alternatives |
| Complete solution without questions | Assumed requirements | Verify problem understanding |
| Multiple solutions without trade-off analysis | Shotgun approach | Ask for the trade-offs |
| Enterprise complexity for simple problem | Overengineering | Apply scope-guard |

## Integration Points

### With proof-of-work

**Understanding before claiming completion:**

```markdown
## Proof-of-Work + Understanding Verification

Before marking `proof:completion-proven`:
- [ ] Can explain implementation without referencing source
- [ ] Have tested by intentionally breaking it
- [ ] Can predict failure modes
- [ ] Have documented WHY not just WHAT
```

### With scope-guard

**Understanding as complexity cost:**

When scoring Worthiness, raise the Complexity score if:
- Solution was copied without modification
- Cannot explain why specific approach was chosen
- Adding technology/pattern you haven't used before
- Solution complexity exceeds problem complexity

Code you could not explain to someone else counts as not understood.

### With rigorous-reasoning

Agreement without a check is the reasoning form of cargo cult code.
Before praising an approach, evaluate it. Before calling it correct,
verify it. Before agreeing with a pattern, understand it. Before saying
it should work, test it.

### With iron-law-enforcement

**Cargo cult TDD anti-patterns:** tests that look right but do not
verify behavior.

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

## Recovery Protocol

When cargo cult code is detected:

### Step 1: Record the Gap

Write down, in the PR description or the working notes:

```markdown
## Understanding Gap: [code/pattern/practice]

### Known
- [List concrete understanding]

### Not yet known
- [List gaps, specifically]

### Risk
- Probability of hidden bugs: [Low/Medium/High]
- Debugging difficulty if issues arise: [Low/Medium/High]
```

### Step 2: Fill the Gap or Remove

**Option A: Learn it**
1. Read official documentation (not blog posts)
2. Build a minimal spike to understand behavior
3. Apply Five Whys until you can teach it

**Option B: Remove it**
1. Delete the cargo cult code
2. Find simpler solution you understand
3. Document why the "advanced" solution was rejected

### Step 3: Prevent Recurrence

Add a check where the gap got through: a review checklist item, a test
that pins the behavior the code was copied for, or a scope-guard note
on the dependency. Generated code gets the same review as code from a
new contributor.

## Evidence Format

When documenting understanding verification:

```markdown
[U1] Understanding Claim: [What you're claiming to understand]
     Five Whys Applied:
       - Why this approach? [Answer]
       - Why not X alternative? [Answer]
       - What breaks if changed? [Answer]
     Verification Method: [How you tested understanding]
     Confidence: [High/Medium/Low]
     Gaps Acknowledged: [Any remaining uncertainty]
```

## The Fundamental Rule

Code that is not understood is not shipped. This holds for:
- AI-generated code
- Stack Overflow snippets
- Tutorial code
- "Best practice" boilerplate
- Legacy code you inherited

## Sources

This module synthesizes research from:
- [Wikipedia: Cargo cult programming](https://en.wikipedia.org/wiki/Cargo_cult_programming)
- [NDepend Blog: Programming by Coincidence](https://blog.ndepend.com/cargo-cult-programming/)
- [Medium: AI Creating New Breed of Cargo Cult Programmers](https://medium.com/@egek92/how-ai-is-creating-a-new-breed-of-cargo-cult-programmers-3e44d0bbb047)
- [ACM: Software Reuse in the Generative AI Era](https://dl.acm.org/doi/10.1145/3755881.3755981)
- [Addy Osmani: First Principles for Software Engineers](https://addyosmani.com/blog/first-principles-thinking-software-engineers/)
- [Codurance: TDD Anti-Patterns](https://www.codurance.com/publications/tdd-anti-patterns-chapter-2)
