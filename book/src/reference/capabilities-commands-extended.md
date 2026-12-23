# Command Reference: Extended Plugins

Flag and option documentation for extended plugin commands (memory-palace,
parseltongue, pensive, spec-kit, scribe, scry, hookify, leyline).

**Core plugins**: [Abstract, Attune, Conserve, Imbue,
Sanctum](capabilities-commands.md)

**See also**: [Capabilities Reference][cap-ref] |
[Skills][cap-skills] | [Agents][cap-agents] |
[Hooks][cap-hooks] | [Workflows][cap-wf]

---

## Memory Palace Plugin

### `/memory-palace:garden`
Manage digital gardens.

```bash
# Usage
/garden [ACTION] [--path PATH]

# Actions
tend           Review and update garden entries
prune          Remove stale/low-value entries
cultivate      Add new entries from queue
status         Show garden health metrics

# Options
--path PATH    Garden path (default: docs/knowledge-corpus/)
--dry-run      Preview changes
--score N      Minimum score threshold for cultivation

# Examples
/garden tend                    # Review garden entries
/garden prune --dry-run         # Preview what would be removed
/garden cultivate --score 70    # Add high-quality entries
/garden status                  # Show health metrics
```

### `/memory-palace:navigate`
Search across knowledge palaces.

```bash
# Usage
/navigate QUERY [--scope SCOPE] [--type TYPE]

# Options
--scope SCOPE    Search scope: local|corpus|all
--type TYPE      Content type: docs|code|web|all
--limit N        Maximum results (default: 10)
--relevance N    Minimum relevance score

# Examples
/navigate "authentication patterns" --scope corpus
/navigate "pytest fixtures" --type docs --limit 5
```

### `/memory-palace:palace`
Manage knowledge palaces.

```bash
# Usage
/palace [ACTION] [PALACE_NAME]

# Actions
create NAME    Create new palace
list           List all palaces
status NAME    Show palace status
archive NAME   Archive palace

# Options
--template TEMPLATE    Palace template: session|project|topic
--from FILE           Initialize from existing content

# Examples
/palace create project-x --template project
/palace list
/palace status project-x
/palace archive old-project
```

### `/memory-palace:review-room`
Review items in the knowledge queue.

```bash
# Usage
/review-room [--status STATUS] [--source SOURCE]

# Options
--status STATUS    Filter by status: pending|approved|rejected
--source SOURCE    Filter by source: webfetch|websearch|manual
--batch N          Review N items at once
--auto-score       Auto-generate scores

# Examples
/review-room --status pending --batch 10
/review-room --source webfetch --auto-score
```

---

## Parseltongue Plugin

### `/parseltongue:analyze-tests`
Test suite health report.

```bash
# Usage
/analyze-tests [PATH] [--coverage] [--flaky]

# Options
--coverage    Include coverage analysis
--flaky       Detect potentially flaky tests
--slow N      Flag tests slower than N seconds
--missing     Find untested code

# Examples
/analyze-tests tests/ --coverage
/analyze-tests --flaky --slow 5
/analyze-tests src/api/ --missing
```

### `/parseltongue:run-profiler`
Profile code execution.

```bash
# Usage
/run-profiler [COMMAND] [--type TYPE]

# Options
--type TYPE    Profiler type: cpu|memory|line|call
--output FILE  Output file for profile data
--flame        Generate flame graph
--top N        Show top N hotspots

# Examples
/run-profiler "python main.py" --type cpu
/run-profiler "pytest tests/" --type memory --flame
/run-profiler --type line --top 20
```

### `/parseltongue:check-async`
Async pattern validation. Runs `parseltongue analyze-async` and reports
blocking calls, missing awaits, error handling, timeouts, resource cleanup,
concurrency patterns and race conditions as JSON. It takes a path and no
options.

```bash
# Usage
/check-async [PATH]

# Examples
/check-async src/api/handlers.py
/check-async src/
```

---

## Pensive Plugin

### `/pensive:full-review`
Unified code review.

```bash
# Usage
/full-review [PATH] [--scope SCOPE] [--output FILE]

# Options
--scope SCOPE    Review scope: changed|staged|all
--output FILE    Save review to file
--severity MIN   Minimum severity: critical|high|medium|low
--categories     Include categories: bugs|security|style|perf

# Examples
/full-review src/ --scope staged
/full-review --scope changed --severity high
/full-review . --output review.md --categories bugs,security
```

### `/pensive:architecture-review`
Architecture assessment.

```bash
# Usage
/architecture-review [PATH] [--depth DEPTH]

# Options
--depth DEPTH    Analysis depth: surface|standard|deep
--patterns       Identify architecture patterns
--anti-patterns  Flag anti-patterns
--suggestions    Generate improvement suggestions

# Examples
/architecture-review src/ --depth deep
/architecture-review --patterns --anti-patterns
```

### `/pensive:rust-review`
Rust-specific review.

```bash
# Usage
/rust-review [PATH] [--safety]

# Options
--safety     Focus on unsafe code analysis
--lifetimes  Analyze lifetime patterns
--memory     Memory safety review
--perf       Performance-focused review

# Examples
/rust-review src/lib.rs --safety
/rust-review --lifetimes --memory
```

### `/pensive:test-review`
Test quality review.

```bash
# Usage
/test-review [PATH] [--coverage]

# Options
--coverage     Include coverage analysis
--patterns     Review test patterns (AAA, BDD)
--flaky        Detect flaky test patterns
--gaps         Find testing gaps

# Examples
/test-review tests/ --coverage
/test-review --patterns --gaps
```

### `/pensive:shell-review`
Shell script safety and portability review.

```bash
# Usage
/shell-review [FILES...] [--strict]

# Options
--strict       Strict POSIX compliance
--security     Security-focused review
--portability  Check cross-shell compatibility

# Examples
/shell-review scripts/*.sh --strict
/shell-review --security install.sh
```

### `/pensive:skill-review`
Analyze skill runtime metrics and stability. This is the canonical command for
skill performance analysis (execution counts, success rates, stability gaps).

For static quality analysis (frontmatter, structure),
use `abstract:skill-auditor`.

The command runs `plugins/pensive/scripts/skill_review.py` over the logs
abstract's skill hooks write, skipping test and dogfood sessions. Load time
and outcome describe the Skill tool call that loads `SKILL.md`, not the work
the skill guides afterward.

```bash
# Usage
/skill-review [--plugin PLUGIN] [--skill REF] [--unstable-only] [--top N]
              [--all-plugins] [--recommendations] [--format json]

# Options
--plugin PLUGIN      Limit to one plugin's skills
--skill REF          One skill, as plugin:skill
--unstable-only      Only skills with a stability gap above 0.3
--top N              The N most executed skills
--all-plugins        One row per plugin
--recommendations    Group skills into critical, unstable, monitor, healthy
--format json        JSON output

# Examples
/skill-review --plugin sanctum
/skill-review --unstable-only
/skill-review --skill imbue:proof-of-work
/skill-review --all-plugins --format json
```

---

## Spec-Kit Plugin

### `/speckit-startup`
Bootstrap specification workflow.

```bash
# Usage
/speckit-startup [--dir DIR]

# Options
--dir DIR    Specification directory (default: .specify/)
--template   Use template structure
--minimal    Minimal specification setup

# Examples
/speckit-startup
/speckit-startup --dir specs/
/speckit-startup --minimal
```

### `/speckit-clarify`
Generate clarifying questions.

```bash
# Usage
/speckit-clarify [TOPIC] [--rounds N]

# Options
TOPIC        Topic to clarify
--rounds N   Number of question rounds
--depth      Deep clarification
--technical  Technical focus

# Examples
/speckit-clarify "user authentication"
/speckit-clarify --rounds 3 --technical
```

### `/speckit-specify`
Create specification.

```bash
# Usage
/speckit-specify [--from FILE] [--output DIR]

# Options
--from FILE    Input source (brainstorm, requirements)
--output DIR   Output directory
--type TYPE    Spec type: full|api|data|ui

# Examples
/speckit-specify --from requirements.md
/speckit-specify --type api --output .specify/
```

### `/speckit-plan`
Generate implementation plan.

```bash
# Usage
/speckit-plan [--from SPEC] [--phases]

# Options
--from SPEC    Source specification
--phases       Include phase breakdown
--estimates    Include time estimates
--dependencies Show task dependencies

# Examples
/speckit-plan --from .specify/spec.md
/speckit-plan --phases --estimates
```

### `/speckit-tasks`
Generate task breakdown.

```bash
# Usage
/speckit-tasks [--from PLAN] [--parallel]

# Options
--from PLAN      Source plan
--parallel       Mark parallelizable tasks
--granularity    Task granularity: coarse|medium|fine
--assignable     Make tasks assignable

# Examples
/speckit-tasks --from .specify/plan.md
/speckit-tasks --parallel --granularity fine
```

### `/speckit-implement`
Execute implementation plan.

```bash
# Usage
/speckit-implement [--phase PHASE] [--task ID] [--continue]

# Options
--phase PHASE   Execute specific phase
--task ID       Execute specific task
--continue      Resume from checkpoint
--parallel      Enable parallel execution

# Examples
/speckit-implement --phase setup
/speckit-implement --task T1.2
/speckit-implement --continue
```

### `/speckit-converge`
Append unbuilt work as new convergence tasks.

```bash
# Usage
/speckit-converge [PATH]

# Options
PATH  Path to spec/plan/tasks artifacts

# Examples
/speckit-converge
/speckit-converge .specify
```

### `/speckit-checklist`
Generate implementation checklist.

```bash
# Usage
/speckit-checklist [--type TYPE] [--output FILE]

# Options
--type TYPE    Checklist type: ux|test|security|deployment
--output FILE  Output file
--interactive  Interactive completion mode

# Examples
/speckit-checklist --type security
/speckit-checklist --type ux --output checklists/ux.md
```

### `/speckit-analyze`
Check artifact consistency.

```bash
# Usage
/speckit-analyze [--strict] [--fix]

# Options
--strict    Strict consistency checking
--fix       Auto-fix inconsistencies
--report    Generate consistency report

# Examples
/speckit-analyze
/speckit-analyze --strict --report
```

---

## Scribe Plugin

### `/slop-scan`

**Consolidated:** This command wrapper has been removed.
`slop-scan` is now agent-only via the `slop-hunter` agent.
Invoke directly with `Agent(scribe:slop-hunter)`.

~~Scan files for AI-generated content markers.~~

```bash
# Usage (now agent-only)
Agent(scribe:slop-hunter)

# Or use the slop-detector skill directly:
Skill(scribe:slop-detector)
```

### `/style-learn`
Create style profile from examples.

```bash
# Usage
/style-learn [FILES] --name NAME

# Options
FILES         Example files to learn from
--name NAME   Profile name
--merge       Merge with existing profile

# Examples
/style-learn good-examples/*.md --name house-style
/style-learn docs/api.md --name api-docs --merge
```

### `/doc-polish`
Clean up AI-generated content.

```bash
# Usage
/doc-polish [FILES] [--style NAME] [--dry-run]

# Options
FILES         Files to polish
--style NAME  Apply learned style
--dry-run     Preview changes without writing

# Examples
/doc-polish README.md
/doc-polish docs/*.md --style house-style
/doc-polish **/*.md --dry-run
```

### `/doc-generate`
Generate new documentation.

```bash
# Usage
/doc-generate TYPE [--style NAME] [--output FILE]

# Options
TYPE          Document type: readme|api|changelog|usage
--style NAME  Apply learned style
--output FILE Output file path

# Examples
/doc-generate readme
/doc-generate api --style api-docs
/doc-generate changelog --output CHANGELOG.md
```

### `/doc-verify`

**Consolidated:** This command wrapper has been removed.
`doc-verify` is now agent-only via the `doc-verifier` agent.
Invoke directly with `Agent(scribe:doc-verifier)`.

~~Validate documentation claims with proof-of-work.~~

```bash
# Usage (now agent-only)
Agent(scribe:doc-verifier)

# Or use the doc-generator skill with verification mode:
Skill(scribe:doc-generator)
```

---

## Scry Plugin

### `/scry:record-terminal`
Create terminal recording.

```bash
# Usage
/record-terminal [COMMAND] [--output FILE] [--format FORMAT]

# Options
COMMAND         Command to record
--output FILE   Output file (default: recording.gif)
--format FORMAT Output format: gif|svg|mp4|tape
--width N       Terminal width
--height N      Terminal height
--speed N       Playback speed multiplier

# Examples
/record-terminal "make test" --output demo.gif
/record-terminal --format svg --width 80 --height 24
```

### `/scry:record-browser`
Record browser session.

```bash
# Usage
/record-browser [URL] [--output FILE] [--actions FILE]

# Options
URL             Starting URL
--output FILE   Output file
--actions FILE  Playwright actions script
--headless      Run headless
--viewport WxH  Viewport size

# Examples
/record-browser "http://localhost:3000" --output demo.mp4
/record-browser --actions test-flow.js --headless
```

---

## Hookify Plugin

### `/hookify:install`
Install hooks.

```bash
# Usage
/hookify:install [HOOK_NAME] [--plugin PLUGIN]

# Options
HOOK_NAME       Specific hook to install
--plugin PLUGIN Install hooks from plugin
--all           Install all available hooks
--dry-run       Preview installation

# Examples
/hookify:install memory-palace-web-processor
/hookify:install --plugin conserve
/hookify:install --all --dry-run
```

### `/hookify:configure`
Configure hook settings.

```bash
# Usage
/hookify:configure [HOOK_NAME] [--enable|--disable] [--set KEY=VALUE]

# Options
HOOK_NAME         Hook to configure
--enable          Enable hook
--disable         Disable hook
--set KEY=VALUE   Set configuration value
--reset           Reset to defaults

# Examples
/hookify:configure memory-palace --set research_mode=cache_first
/hookify:configure context-warning --disable
```

### `/hookify:list`
List installed hooks.

```bash
# Usage
/hookify:list [--plugin PLUGIN] [--status]

# Options
--plugin PLUGIN  Filter by plugin
--status         Show enabled/disabled status
--verbose        Show full configuration

# Examples
/hookify:list
/hookify:list --plugin memory-palace --status
```

---

## Leyline Plugin

### `/leyline:migrate-marketplace`
Move an install from `claude-night-market` to `night-market-flow`, with its
saved data and options.

```bash
# Usage
/migrate-marketplace [--apply]

# Options
--apply    Move the plugins without asking first
```

### `/leyline:reinstall-all-plugins`
Refresh all plugins.

```bash
# Usage
/reinstall-all-plugins [--force] [--clean]

# Options
--force    Force reinstall even if up-to-date
--clean    Clean install (remove then reinstall)
--verify   Verify installation after reinstall

# Examples
/reinstall-all-plugins
/reinstall-all-plugins --clean --verify
```

### `/leyline:update-all-plugins`
Update all plugins.

```bash
# Usage
/update-all-plugins [--check] [--exclude PLUGINS]

# Options
--check           Check for updates only
--exclude PLUGINS Comma-separated plugins to skip
--major           Include major version updates

# Examples
/update-all-plugins
/update-all-plugins --check
/update-all-plugins --exclude "experimental,beta"
```

---

**Core plugins**: [Abstract, Attune, Conserve, Imbue,
Sanctum](capabilities-commands.md)

**See also**: [Skills][cap-skills] |
[Agents][cap-agents] | [Hooks][cap-hooks] |
[Workflows][cap-wf]

[cap-ref]: capabilities-reference.md
[cap-cmd]: capabilities-commands.md
[cap-cmd-ext]: capabilities-commands-extended.md
[cap-skills]: capabilities-skills.md
[cap-agents]: capabilities-agents.md
[cap-hooks]: capabilities-hooks.md
[cap-wf]: capabilities-workflows.md
