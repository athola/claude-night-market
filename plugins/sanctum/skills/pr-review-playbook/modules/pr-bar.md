---
name: pr-bar
description: >-
  The bar every pull request is held to: one job, a test that shows it,
  realistic cases, existing and updated behavior, scope, and the ask,
  plus the shape of the posted review and the description.
parent_skill: sanctum:pr-review-playbook
category: review-infrastructure
tags: [pr, review, split, tests, description]
estimated_tokens: 1100
---

# The Pull Request Bar

A pull request is one change a person can read and revert on its own. A
merge request is the same thing on GitLab. Reader: a session running
`/pr-review`. Phase 1 reads The Ask, Phase 3.5 reads One Job, Phase 4
reads Tests and Realistic Cases, and Phase 6 reads the rest.

This module is the authority on what counts as a finding, whether to
split, and the shape of the report. When
`Skill(pensive:red-team-review-playbook)` runs on the same change, its
passes still gather the evidence, and this module wins where the two
disagree.

## One Job

The diff does one job. A second job is a second request.

- Split when the diff holds two asks, or a fix riding with an unrelated
  change.
- Stack a later request only when it needs the earlier one.
  `Skill(sanctum:stack-create)` builds the stack.

A split is never BLOCKING. Splitting is the author's call. The split is
an IN-SCOPE finding, and it goes first in the report, on the `Split:`
line.

## Tests

The change shows itself in a test. The test fails on the old code and
passes on the new code. An existing test counts when the change is what
makes that test pass. A test that would pass on the old code does not
count.

A refactor changes no behavior. No test can fail on its old code. Its
tests pass on both sides, and the `Test:` line names them. A change with
no behavior to test, such as a docs edit, says so on the `Test:` line.

A test that fails first and then passes is the minimum. It shows that
the change does something. Whether it does the right thing is the
review's job.
Phase 4 runs each new or changed test against the merge base.

## Realistic Cases

A review finding is a case that happens in normal operation, or one step
outside it. A missing file, an empty list, or a value an operator can
set counts. A crashed process, a broken database, or a setup nobody runs
does not. Leave that case out of the review: it is IGNORE.

Reachability sets admission only. A reachable case stays in at every
severity.

## Behavior

Say what happens today. That is the existing behavior. Say what happens
after the change. That is the updated behavior. Use the same words for
the same things in both sentences. A description or a review that skips
either one is unfinished.

## Scope

Name what the change touches. Name what breaks if the change is wrong.
The diff is the smallest change that does the step. A commit that
belongs to another request stays out.

## The Ask

Name the work item. Say which step of that work this request is.
Reference an issue as `#N`, which GitHub and GitLab both read as an
issue. GitLab writes a merge request as `!N`. When the ask has no issue,
name the ask in one sentence.

## Writing

These rules apply to every sentence `/pr-review` posts.

1. Write one idea per sentence, in short plain English.
2. Use the same words for the same thing every time.
3. Define each term the first time it appears.
4. Give numbers instead of adjectives: "2 callers", not "several".
5. A review note says the rule, then stops. The first sentence is the
   rule. The second says where this change breaks it, with the
   `file:line` evidence. There is no third sentence.

Headings, tables, and lists are for scanning. Phase 1.7 step 5 audits
the text for slop before anything posts.

## The Review

The summary review posted on the pull request takes this shape:

```markdown
## PR Review Summary

<what the change is: the things it touches, then its steps>

Existing: <what happens today>
Updated: <what happens after this change, in the same words>

- [B1] BLOCKING. <the rule>. <where this change breaks it, at `file:line`>.
- [S1] IN-SCOPE. <the rule>. <where this change breaks it, at `file:line`>.

Split: <one job, or the jobs to separate>
Ask: <#N and the step, or that no ask is named>
Test: <the test that shows the change, or that there is none>
```

With no findings, write `None` where the finding lines go. Each finding
keeps its id from the local report. `/fix-pr` maps the summary to
findings by that id, and inline threads by file and line, because an
inline comment carries no id. Inline comments keep The Finding Comment
shape in `suggestion-comments.md`.

The Why, Proof, and Teachable Moment paragraphs from
`educational-insights.md` are not posted. They stay in the local report,
under each finding's id, next to its Location and Anchor.

## The Description

The repository's own template comes first. A repository ships one as
`.github/PULL_REQUEST_TEMPLATE*`, in any letter case and as a file or a
folder, or as a file under `.gitlab/merge_request_templates/`. When it
does, its headings win. In Phase 1, before the review posts, `/pr-review`
checks that the description names the work item, the step, the existing
behavior, and the updated behavior. Each one missing is an IN-SCOPE
finding.

When the repository has no template and the description is empty, write
this one:

```markdown
## Overview

#N: <one plain English sentence naming the ask>.

- **Step:** <what this request finishes>

## Behavior (Current)

<what happens today in plain English>

## Behavior (Desired)

<what happens after this change in the same plain English words>

## Terms

| Term | Meaning |
| --- | --- |
| **<Term>** | <one plain English sentence> |

## Changes

- <one short plain English sentence per change>

## How It Works (vs. Previous)

1. **<Lead-in>:** <how this step works now compared to before>
2. **<Lead-in>:** <how this step works now compared to before>

## Tests

1. `<name>`
```

Use the Terms table when there are several terms. One term fits in a
sentence under Overview. Leave class names, method calls, field names,
file paths, and code expressions out of every section above Tests. Use
backticks only for test names under Tests, git refs, and quoted UI
strings.

## Why These Rules

| Rule | Evidence |
|------|----------|
| One Job | In bug-fix commits, only 17% to 32% of all changes fix the bug. Counting production code alone, 66% to 87% do ([tangling]). |
| Tests | On SWE-bench Verified, 7.8% of generated patches counted as correct while failing the developer-written tests ([solved]). A fail-to-pass test is the floor. |
| Realistic Cases | One open-source review prompt reads "Do not speculate that a change might break other code unless you can identify the specific affected code path" ([pr-agent]). |
| Behavior | Angular's pull request template asks "What is the current behavior?" and "What is the new behavior?" ([angular]). |
| Review notes | Comments rated useful share more vocabulary with the changed code and name code elements, across 1,116 comments ([useful]). The second sentence carries `file:line` for that reason. |
| Teaching kept local | Of 793 Gerrit comments, 42% gave a suggestion with no explanation, and the explanation a reader needs differs by reader ([explain]). The paragraphs are kept, off the pull request. |
| Description | More than 34% of 333K pull request descriptions were empty ([empty]). Across 80K pull requests, stating the feedback wanted best predicted acceptance ([value]). The research for this module found no study of a fixed list of sections. A repository's own template therefore wins. |

[tangling]: https://arxiv.org/abs/2011.06244
[solved]: https://arxiv.org/abs/2503.15223
[pr-agent]: https://github.com/qodo-ai/pr-agent/blob/main/pr_agent/settings/pr_reviewer_prompts.toml
[angular]: https://github.com/angular/angular/blob/main/.github/PULL_REQUEST_TEMPLATE.md
[useful]: https://arxiv.org/abs/1807.04485
[explain]: https://arxiv.org/abs/2311.09020
[empty]: https://arxiv.org/abs/1909.06987
[value]: https://arxiv.org/abs/2602.14611
