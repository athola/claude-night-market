---
module: domain-terminology
description: Standard field terms over home-grown words, with safe renames
parent_skill: pensive:code-refinement
category: code-quality
tags: [naming, terminology, glossary, refactoring, compatibility]
dependencies: [Read, Grep, Glob, Bash]
estimated_tokens: 900
---

# Domain Terminology Module

Code that invents its own word for a concept its field already names costs every
reader a translation step. A networking engineer who reads "named peer" has to
discover it means "bootstrap peer". This module finds those words and replaces
them safely.

## What To Look For

1. **Home-grown words.** A word the project coined where the field has a
   standard one. The field is whatever the code implements: a protocol stack, a
   database, distributed systems, RF and radio, payments, compilers. Example:
   "class" for TCP vs QUIC where the project's own enum says transport protocol.
2. **Collisions with a standard meaning.** A standard word used for something
   else. These rank highest because readers are confidently wrong. Examples:
   "pacing" for longer timer intervals when the transport layer uses it for
   packet spacing, or "handshake" for an application exchange next to the TLS
   handshake.
3. **Overloads.** One word with two meanings in the same files, such as "pin"
   for a pinned dependency revision and a pinned storage block, or "link" for a
   radio link and a connection.
4. **Synonyms.** Several words for one concept, such as "holder" and "provider"
   for the same peer one call apart, or five names for one resurrected record.

## Survey Before Renaming

- Split the codebase by domain and survey each area separately (parallel agents
  work well). For every candidate, record the meaning with a `file::symbol`
  citation, separate prose and identifier counts, the proposed term with its
  **source** (spec name, library type, RFC, textbook concept), whether it
  touches an external contract, and a CHANGE / KEEP / UNSURE verdict.
- Default to KEEP. A word that is correct, idiomatic, or informal but defined
  where it is used stays. Style-only rewrites are out of scope.
- Reject a replacement that is itself home-grown. Swapping "pacing" for
  "cadence" moves the problem. Pick the sourced term, or keep the word and
  define it.
- Check each proposed rename against the code itself. Survey summaries drop
  detail. Typical errors: a set that holds only direct connections renamed
  "connected" when the library calls relayed peers connected too, or two roles
  in one protocol mapped onto another protocol's roles.
- Factual contradictions found during the survey (two docs naming different
  hardware) are reported, not "fixed" by picking one.
- Put naming choices that outlive the change in front of the user: replacement
  terms with no obvious standard, and any new external name.

## External Contracts

Config keys, environment variables, IPC and API method or field names,
serialized field names, database columns, wire protocol ids and file names other
tools read are external contracts. Rename them only with a compatibility path,
and test it first:

| Contract | Compatibility path |
|---|---|
| Config key | Keep the old key as a permanent alias. A loader that skips unknown keys otherwise drops the setting silently |
| Environment variable or file | Read the new name first, then fall back to the old one |
| Database column | A migration that renames the column, plus a test that upgrades an old-schema database |
| IPC or serialized field | A paired change in every consumer repo, merged together |
| Wire protocol id | A version bump; state whether old and new builds can still talk |

Tests for an alias cover four cases: old name applies, new name applies, both
set (with defined precedence), and the old name raises no unknown-key warning.

## Applying Renames

- **An empty grep proves nothing.** A search for "named peer" misses "named in
  the environment", `let named`, and plurals. Dump every word-boundary hit of
  every form to a table, mark each one change or keep by its meaning, and review
  the keeps before editing.
- Script each rename with a count assertion per replacement, so it fails loudly
  when the code moved, and can be replayed after a rebase.
- **One term per commit**, as a `refactor:` commit whose body names the standard
  term and its source. Each commit must be reversible on its own.
- Build every target the rename can reach: platform-only code, secondary crates
  or packages, other-language bindings, and generated or vendored copies of
  renamed files.
- Find tests that assert on source text or log strings, and update them so they
  still test something.
- Keep doc comments on their item. Insert new lines above a doc block, not
  between it and the item.
- After merging, update the issues, TODO comments, and notes that cite the old
  symbol names.
