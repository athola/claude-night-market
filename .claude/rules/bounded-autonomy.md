**Give the model a map and a destination, not turn-by-turn
directions!**

Every skill, command, agent, and hook in this repository is written to
a session that can already reason. Its job is to supply what that
session cannot know: the destination, the boundaries, and the local
facts. The route between them is the model's to choose, because the
model can see the situation and the author could not.

This rule inverts a doctrine this repository used to hold. The old
`persuasion-principles` module argued for maximizing compliance,
citing a study in which persuasive phrasing raised instruction
adherence from 33% to 72%. That study measured compliance, not
correctness. Doubling adherence helps only where the instruction fits
the situation in front of it, and doubles the damage where it does
not.

## What to write instead

Three parts, in this order:

- **Intent**: what a good outcome looks like, and why it matters
- **Constraints**: the boundaries that must hold, and what is behind
  each one
- **Exit criteria**: how anyone can check afterward that it worked

Then stop. By default, do not narrate the steps between. A twelve-step
procedure fails whole when step four meets a repository the author did
not imagine, and it fails silently, because the instructions were
followed.

Steps belong where the order or the exact form is load-bearing: a
destructive or fragile operation, a sequence that must run as written,
a validate-fix-repeat loop against a checker. Anthropic's skill
guidance draws the same line, "Match the level of specificity to the
task's fragility and variability": exact instructions on a narrow
bridge, general direction in an open field. A required sequence states
where it applies and what to do when it does not fit. SkillsBench
traced its skills that lowered pass rates to "a single 'correct'
pipeline without applicability boundaries or lightweight fallbacks".

An example earns its place the same way, when the output must match a
form the model could not infer. A step list or code block is not a
quality signal by itself, and `abstract`'s skill auditor does not
score one.

## The strength budget

| Strength | For | Test |
|----------|-----|------|
| Invariant | Unrecoverable if wrong | Trust boundary, credential, destructive command, safety-critical contract |
| Default | This repo's pick among defensible options | A reader may deviate with a stated reason |
| Map | Everything else | Local facts the model cannot derive |

Most content belongs in the third row. An invariant needs a named
failure this repository actually hit, with a linked issue or journal
entry. "A model might get this wrong" is not evidence.

## Retired patterns

Do not add these, and remove them when editing a file that has them.
`plugins/abstract/scripts/scaffolding_audit.py` finds them, and
`scripts/check_scaffolding_drift.py` blocks a commit that adds one to a
shipped skill:

- **Rationalization tables** pairing a thought with why it is wrong.
  They foreclose the case where the thought was correct, which is the
  only case that matters.
- **"Cannot be overridden by other skills, hooks, or
  rationalization."** Unfalsifiable by construction: it recasts every
  disagreement as bad faith, including the ones where the instruction
  is simply wrong about the situation.
- **"If you think this doesn't apply, reconsider - it probably does."**
  Instructs a session to distrust its own read in favor of an author
  who never saw it.
- **Intensity ladders** that escalate phrasing by skill category. If a
  skill is passed over where it applies, the description is wrong.
  Pressure language hides that bug rather than fixing it.
- **Ceremonial declarations** required before work begins. They
  produce the announcement, not the behavior, and cost context either
  way.

## Where this rule does not apply

- **Trust boundaries.** Validating untrusted input, handling secrets,
  and blocking destructive commands stay imperative. Being loose there
  is not judgment, it is a vulnerability.
- **Safety-critical code.** `Skill(pensive:safety-critical-patterns)`
  requires defensive checks by design. When the two conflict,
  safety-critical wins.
- **Deterministic machine contracts.** Hook exit codes, JSON schemas,
  and CLI argv are specifications, not advice. Precision there is not
  over-prescription.
- **Recorded failures.** A constraint tracing to a real incident keeps
  its force. Cite the incident.

## Pruning is part of the job

Skills accumulate sediment: people add and never remove. A stale skill
does not sit inert, it is read, believed, and acted on. Deleting one
that no longer matches the codebase is maintenance and loses no
capability.

Before adding a skill, ask whether it carries something a competent
session could not derive. If it restates a general practice, it is a
reminder competing for context with the repository's actual secrets.

## Why this rule exists

The concern is not stylistic. Instruction load measurably degrades
reasoning, and the effect is largest where a working prompt gets
surrounded by accumulated additions.

Every arXiv row below was read from the paper's own abstract. An earlier
version of this table claimed the first paper found a threshold of
"roughly 15 simultaneous constraints". It contains no such number.
That claim came from a research summary, was not checked against the
source, and was wrong. The real finding is sharper.

| Source | Finding |
|--------|---------|
| "Prompt Complexity Dilutes Structured Reasoning" ([arXiv 2603.13351](https://arxiv.org/abs/2603.13351)) | A STAR-structured prompt scored 100% on a reasoning task in isolation, verified at n=100. The same reasoning scored 0% and 30% when placed inside a 60-line production prompt that had grown by iterative additions of style guidelines, format instructions and profile features. The abstract attributes the drop to competing instructions: directives like "Lead with specifics" forced conclusion-first output and reversed the reason-then-conclude order. Claude Sonnet 4.6, 20 trials per condition, one task, one author |
| "SkillsBench" ([arXiv 2602.12670](https://arxiv.org/abs/2602.12670)) | Curated skills raised agent pass rates from 33.9% to 50.5%. Compact and standard-length skills (+19.0 and +21.5 points) beat detailed (+14.5) and comprehensive documentation (+0.7). Skills hurt when they prescribed a heavyweight pipeline with no applicability boundaries. Self-generated skills scored 8 to 11.5 points below no skill |
| Anthropic, [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) | "Match the level of specificity to the task's fragility and variability." "Only add context Claude doesn't already have." Keep SKILL.md under 500 lines. Only `name` and `description` are pre-loaded for discovery |
| "On the Paradoxical Interference between Instruction-Following and Task Solving" ([arXiv 2601.22047](https://arxiv.org/abs/2601.22047)) | Inserting a constraint that the model's own correct answer already satisfied still caused substantial performance drops, across mathematics, multi-hop QA and code generation, including on Claude Sonnet 4.5. Failed cases allocated significantly more attention to the constraint than successful ones |
| "When Built-in Thinking Helps and Hurts" ([arXiv 2606.09662](https://arxiv.org/abs/2606.09662)) | On IFEval with Qwen3 1.7B-32B, reasoning moves the aggregate pass rate by only -0.55 to -3.52 points while 10-20% of individual prompts flip between pass and fail. It helps Planning constraints (counting, structure, coordination) and consistently hurts Precision constraints (exact local form) |
| "Structure Tax" ([AACL 2026](https://aclanthology.org/2026.aacl-long.209/)) | Across many models, datasets and schemas, reasoning-first field order matches or beats free-form accuracy, while answer-first order causes steep drops, most in smaller models. Peer reviewed |
| "Thinking Out of Order" ([arXiv 2601.22035](https://arxiv.org/abs/2601.22035)) | A prompt asking for the answer before the reasoning cost autoregressive models up to a 67% relative accuracy drop against chain-of-thought order, on GSM8K, Math500 and ReasonOrderQA |
| "One Token Away from Collapse" ([arXiv 2604.13006](https://arxiv.org/abs/2604.13006)) | Banning one punctuation mark or common word cut response comprehensiveness 14-48% across seven models; two-pass generation recovered 59-96% of the length. Pairwise judging saw a 23% drop where single-answer judging saw 3.5% |
| Matt Pocock, [mattpocock/skills](https://github.com/mattpocock/skills) | Skills should be "small, easy to adapt, and composable"; the reader is invited to "hack around with them, make them your own" |
| Matt Pocock, "The Missing Manual: How to Write Great Skills" ([talk](https://youtu.be/UNzCG3lw6O0)) | Names pruning as one of four things separating good skill sets from bad: sediment accumulates when people add and never remove |

The first row is the one to sit with. Nothing was wrong with the
reasoning prompt. Style and format directives added one at a time
ended up reordering how the model reasoned, and that was enough to take
a task from solved to unsolved. An earlier version of this paragraph
said nothing in the production prompt contradicted the reasoning. The
abstract says the opposite: the damage came from directives that
competed with it. The lesson is narrower and sharper than "fewer
instructions". Each added directive can override an order the task
depends on, and nobody adding it checks. This repository's
session-start injections are the same shape as the prompt that caused
it.

The SkillsBench and Anthropic rows bound the rule from the other side.
Skills help, and short ones help most, but a required sequence with no
stated limits is where a skill starts to cost.

The Paradoxical Interference row removes the obvious defense. If the
added constraint were merely redundant, the cost would be tokens. It is
not: a constraint the model was already satisfying still cost accuracy,
and the attention measurement says why. Constraints are not free even
when they are right.

The Structure Tax and Thinking Out of Order rows settle what "lead
with the answer" may mean in an instruction. It orders the finished
text: the reasoning happens, then its conclusion goes first in what the
reader sees. An instruction that makes the model commit to an answer
before it reasons is the reordering the first row describes. A
"Result, then Justify" layout scored 5.3 points above chain of thought
in one study (arXiv 2601.07233), which bounds the claim without
reversing it: a presentation order is not a reasoning order. The
Collapse row is why the slop catalog stays out of the drafting prompt
and in the detector (`slop-scan-for-docs.md`).

The Built-in Thinking row is the reason this rule keeps its exceptions.
The paper studies thinking on or off over IFEval, not instruction
styles, and its Planning and Precision split is a post-hoc grouping.
Reading Precision constraints as this rule's trust boundaries and
machine contracts is this rule's extrapolation, not the paper's claim.
On that reading, added structure helps least there, so stating them
plainly and once matters more than stating them loudly.

### What GitSkills does and does not say

[GitSkills](https://arxiv.org/abs/2608.10906) (MSR '27) mined
3,797,117 `SKILL.md` files from 282,200 public repositories in July
2026 and found 1,877,981 distinct contents. Slightly over half of all
skill files in public GitHub are byte-identical copies of another
file: with no registry and no package manager, the format spreads by
copying folders.

That is a corpus finding about distribution. **It measures nothing
about reasoning, prompt complexity, or instruction load**, and it must
not be cited for those. It earns its place here for one reason: the
dominant failure mode in this ecosystem is duplication nobody prunes,
which is the same sediment the Pocock row names.

## Sibling rules

- `prefer-invariants-over-fallbacks.md`: the same instinct applied to
  defensive code. Both say: do not build machinery for a case you
  cannot name.
- `ceremony-requires-need.md`: the same instinct applied to structure.
- `.claude/rules/skill-exit-criteria.md`: exit criteria are the third
  part of the shape above, and are required.

## References

- `plugins/abstract/skills/skill-authoring/modules/persuasion-principles.md`
- `plugins/abstract/shared-modules/skill-selection-judgment.md`
- `plugins/abstract/skills/modular-skills/modules/enforcement-patterns.md`
