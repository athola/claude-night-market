---
module: external-skills
category: reference
dependencies: [Read]
estimated_tokens: 700
---

# External Anti-Slop Skills Compared

For a maintainer deciding whether another skill would do better than
this one, or what to borrow from it. Read on 2026-11-29 (tome session
c63a2875). None of the skills below shows a measured improvement in
the writing it produces, and the two with real evaluations report
against themselves.

| Skill | What it ships | Detects or instructs | Evaluation | License |
|-------|---------------|----------------------|------------|---------|
| stop-slop (hardikpandya) | `SKILL.md`, phrase and structure references, a 1-10 rubric on five dimensions with "below 35/50: revise" | Instructs | None in the repo | MIT |
| unslop (Lauren Tan, `cursor/plugins` pstack) | Numbered rules 3-33: vague attribution, AI vocabulary, "not just X, but Y", dashes, title-case headings, praise openers | Instructs, explicit invocation only | None in the repo | MIT |
| unslop (theclaymethod) | Phrase catalogue plus structure metrics (burstiness, triad density, summary sandwich) | Scanners and model judgment | `evals/CORE-RESULTS.md` reports a no-ship | MIT |
| humanizer (blader) | 26 patterns from Wikipedia's "Signs of AI writing", grouped strongest first | Instructs | A blind preference claim in the README, unverified | MIT |
| unsloppify (petems) | YAML rules with severity, regex and optional replacement; `--fix` | Scanner for punctuation and phrases, model for structure | Tests directory | MIT |
| anti-slop-writing (adewale) | An instruction skill and a tune/holdout eval suite with adversarial false-positive checks | Instructs | Its own baseline missed its joint improvement criterion | MIT |

Two installs exist for the prose unslop. `transitive-bullshit/skills`
adopts it with its license from `cursor/plugins` at a pinned commit,
which is what `npx -y skills add transitive-bullshit/skills --skill
unslop --agent claude-code` installs. A separate `howells/skills`
unslop cleans code, not prose, and shares only the name.

## What this catalog took from them

- The words and phrases its `en.yaml` lacked: inflated words such as
  "supercharge" and "vibrant", marketing buzzwords such as
  "world-class", the "I hope this helps" sign-off, the colon form of
  "Here's the thing", and claims credited to unnamed experts.
- Unslop's rule 13, which bans the em dash and its substitutes alike.
  A practitioner who banned the em dash alone got parentheses in every
  paragraph instead (Flavio Copes, "Choosing anti-slop skills").

## Where this skill differs

The skills above put their rules in the prompt that drafts. This one
keeps them in a detector that reads the finished draft, and the fix
rewrites only what fired. Banning even one word at generation cut
response comprehensiveness 14-48% across seven models, and two-pass
generation recovered most of it (arXiv 2604.13006). The evidence on
bans is mixed: short bans raised reasoning accuracy in another study
(arXiv 2604.02699). The decision and its sources are in ADR-0032.

A detector carries its own cost. One linter author calibrated a score
on blog posts, then saw Hamming's lecture score 39 and Norvig score 63
for contrast pairs that read naturally (Eric Tramel, "Slop Guard").
That is why low and medium findings here go to a person.
