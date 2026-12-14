# Anti-Overengineering Rules

Patterns and rules to prevent overengineering during development.

## Core Rules

### 1. Questions Before Solutions

Ask these before proposing a solution, because the answers decide which
solutions are in range:
- What problem are you solving?
- Where does the application run?
- Who reads the output?
- What's the current pain point?
- What's the stated requirement?

**Anti-pattern:** Offering 3-5 approaches before understanding the need.

### 2. No Abstraction Until Third Use Case

**Rule:** an abstraction waits for its third concrete use case. Before
that, the shape it has to fit is a guess.

**Examples:**
- Two config formats? Use two simple functions.
- Three config formats? Now consider abstraction.
- "We might need..." names no use case.

**Out of scope until the third case:**
- Base classes for 1-2 implementations
- Strategy patterns before third strategy
- Plugin systems for hypothetical future needs

### 3. Defer "Nice to Have" Features

**Rule:** Features without clear business value go to backlog.

**Test:** If you can't answer "Why now?", defer it.

A reason that names no current user, date, or requirement ("users might
want this", "we'll need this eventually", "it's a good practice") scores
as no business value. The scoring constraints below say how.

### 4. Stay Within Branch Budget

**Default budget: 3 major features per branch**

When at budget, adding new feature requires:
- Dropping an existing feature, OR
- Splitting to new branch, OR
- Explicit override with documented justification

**Budget Check Template:**
```
Branch: [branch-name]
Budget: 3 features

Current allocation:
1. [Primary feature]
2. [Secondary feature]
3. [OPEN SLOT or Third feature]

Proposed: [New feature]
Decision: [Fits/Requires split/Requires drop]
```

## Scoring Constraints

- Score small additions. They compound, and the score is what shows it.
- "Eventually" scores Time Criticality at 1. A need with no date is not
  time-critical.
- Half-done work is re-scored from its current state. What was already
  spent is not a reason to spend more.
- "Users might want this" is a Business Value of 1 or 2. Evidence of
  demand raises it, and a guess does not.
- The right way to do it is the simplest way that works.
- Refactoring carries Complexity cost like any other change. Score it.

## Red Flags

**Red flags that indicate overengineering:**
- Enjoying the solution more than solving the problem
- Adding "flexibility" for unspecified future needs
- Creating abstractions before the third use case
- Discussing patterns before discussing requirements
- Branch metrics climbing without proportional value delivery

## Cargo Cult Overengineering

**Additional red flags from cargo cult programming:**

| Pattern | Symptom | Question it has to answer |
|---------|---------|---------------------------|
| **Enterprise Cosplay** | Microservices for a CRUD app | Does this project's scale require it? |
| **Technology Tourism** | Using Kubernetes "like Netflix" | Does this project have Netflix's problems? |
| **Resume-Driven Development** | Adding tech to look impressive | Which user problem does it solve? |
| **Complexity Signaling** | "Production-ready" without defining it | Which specific requirements? |
| **Pattern Worship** | Using patterns because they exist | Which problem does the pattern solve here? |

### Model-Suggested Designs

A model's suggestion sounds equally confident whether or not it is
right, arrives as a full implementation even for a vague requirement,
leans toward "scalable" defaults, and seldom asks whether the feature is
needed. When a model suggests an approach, ask:
- "What simpler alternatives exist?"
- "What are the trade-offs?"
- "What's the minimum version that works?"

### Cargo Cult YAGNI

**YAGNI (You Aren't Gonna Need It)** applies especially to:

| "We might need..." | Scoped as |
|-------------------|-----------|
| "...a plugin system" | Build it when you have 3 plugins |
| "...to scale globally" | Build for current users first |
| "...flexibility here" | Flexibility you don't use is debt |
| "...this configuration option" | Default is right 90% of time |
| "...enterprise features" | Define enterprise requirements first |

**Rule:** a justification whose only reason is "might", "could", or
"eventually" goes to the backlog.

See [../../proof-of-work/modules/anti-cargo-cult.md](../../proof-of-work/modules/anti-cargo-cult.md) for understanding verification protocols.

## "While We're Here" Pattern

**Anti-pattern:** Scope expansion because you're "already working in this area"

**Examples:**
- "While we're here, let's also refactor..."
- "For consistency, we should update..."
- "Since we're touching this file, we could..."

**Response:** Evaluate the additional work with Worthiness formula. If < 1.0, defer to backlog.

## Agent Psychosis Warning Signs

**Source**: [Ronacher: Agent Psychosis](https://lucumr.pocoo.org/2026/1/18/agent-psychosis/)

An agent reinforces whatever direction it is pushed in, which makes
these overengineering signs more likely in agent-assisted work:

| Sign | Indicator | Next step |
|------|-----------|-----------|
| **Dopamine-driven coding** | "Just one more feature" late at night | Stop and review the branch the next day |
| **Sunk cost with AI** | "We spent 4 hours on this approach" | Re-score from the current state, ignoring time already spent |
| **Echo chamber validation** | Only agents and agent users have seen the work | Get a review from someone outside that loop |
| **Defending slop** | "It works, why change it?" for messy code | Apply the understanding verification protocol |

### Vibe Coding Red Flags

| Pattern | What It Looks Like | Why It Costs |
|---------|-------------------|--------------|
| **Massive single commits** | 500+ line additions | No incremental review opportunity |
| **Tab-completion acceptance** | Accepting suggestions without reading | Code nobody read is code nobody can debug |
| **Happy path only** | No error handling, no edge cases | The failures surface in production instead of tests |
| **Abstraction-first** | Interfaces before implementations | The interface guesses at callers that do not exist |

Accumulated, these show up as code that works by coincidence, code
nobody can explain, and tests that pass without verifying behavior.

### Before Claiming Agent-Assisted Work Complete

1. **Understanding**: every significant line can be explained without
   the agent's explanation.
2. **External review**: someone outside the agent loop has reviewed it.
3. **Refactoring balance**: old code was refactored where the new code
   called for it, not only added to.
4. **Test depth**: tests cover failures as well as success.

See [../../proof-of-work/modules/anti-cargo-cult.md](../../proof-of-work/modules/anti-cargo-cult.md) for the full understanding verification protocol.
