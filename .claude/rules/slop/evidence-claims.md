---
paths:
  - "README.md"
  - "**/README.md"
  - "docs/**"
  - "book/**"
---

# Slop layer 3: Evidence-backed claims (READMEs and public docs)

For any quality claim ("production-ready", "fast",
"memory-safe", "scalable", "battle-tested", etc.), verify
the corresponding evidence exists in the same repository:

| Claim | Required evidence |
|-------|-------------------|
| "Production-ready" | CI workflow, release doc, version >= 1.0 |
| "Fast" | `benches/` with reproducible benchmark + numbers |
| "Memory-safe" | `#![forbid(unsafe_code)]` or audited `unsafe` |
| "Scalable" | load tests or capacity numbers |
| "Robust" | concrete error-handling guarantees + test coverage |

Full table and detection commands:
`Skill(scribe:slop-detector)` module `evidence-backed-claims.md`.

No evidence: delete the claim. The bar is evidence, not
modesty.
