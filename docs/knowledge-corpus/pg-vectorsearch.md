---
id: pg-vectorsearch
title: pg_vectorsearch and Vector Indexes for Night Market Retrieval
maturity: seedling
importance_score: 40
routing_type: reference
tags:
  - retrieval
  - vector-search
  - code-search
  - decision-making
sources:
  - https://news.ycombinator.com/item?id=50086165
  - https://github.com/timescale/pg_vectorsearch
  - https://www.tigerdata.com/blog/announcing-pg_vectorsearch-scalable-open-source-vector-search-postgresql
  - https://braindetox.kr/en/posts/pg_vectorsearch_prism_index_vs_pgvector_2026.html
  - https://arxiv.org/abs/2405.12497
  - https://arxiv.org/abs/2611.07579
  - https://arxiv.org/abs/2611.20455
  - https://doi.org/10.48550/arxiv.2607.24882
  - https://doi.org/10.18653/v1/2025.acl-long.1072
  - https://github.com/asg017/sqlite-vec
related_artifacts:
  - plugins/gauntlet/src/gauntlet/search.py
  - plugins/memory-palace/src/memory_palace/corpus/embedding_index.py
  - plugins/tome/src/tome/retrieval/semantic.py
---

# pg_vectorsearch and Vector Indexes for Night Market Retrieval

**Verdict: do not adopt pg_vectorsearch, and do not add an approximate
nearest-neighbor index to any plugin.** It solves a scale problem this
repository does not have, on a server this repository does not run.
Reader: a maintainer deciding whether gauntlet, memory-palace or tome
should gain vector search. Researched 2026-12-04, tome session
`6cee37a1`.

## What it is

pg_vectorsearch is a Timescale (Tiger Data) PostgreSQL extension,
PostgreSQL license, written in C. Its PRISM index is IVF-style: a
hierarchical centroid tree routes a query to posting lists of
RaBitQ-quantized vectors (about 1 bit per dimension), and the survivors
are reranked against full-precision vectors. RaBitQ's error bound lets
the scan discard candidates that cannot be neighbors (Gao and Long,
SIGMOD 2024). It is not a graph index. Tiger Data moved off its earlier
graph index, pgvectorscale, because "portions of the graph could become
unreachable, causing recall to degrade" (HN comment 50087986).

Status as read from the repository with `gh api`: alpha, "meant for
testing, not production"; PostgreSQL 18 or later; v0.1.0 on 2026-10-13
and v0.2.0 on 2026-11-20, which changed the on-disk format and requires
a `REINDEX`. A `WHERE` filter can return fewer rows than `LIMIT`
(issue #188).

## How good is the "faster" claim

Every number is the vendor's. The headline compares against pgvector
HNSW (halfvec) only: no IVFFlat result was published despite the title.
At 100M Cohere vectors, PRISM built in 1h40m on a 128 GiB instance and
answered at p50 6 ms at 95% recall, where HNSW did not finish building
on that box and took 42 hours on a 512 GiB one. At 1M vectors on a
4 GiB instance, PRISM gave p50 3 ms against HNSW's 122 ms. Latency is
p50 only, with no QPS, tail latency, concurrency or HNSW parameters,
and the "quarter of the memory" is instance RAM, not index size
(braindetox.kr critique). Nobody in the 53-comment HN thread reports
running it in production.

## Why it does not fit here

Three independent reasons, any one of which is sufficient.

**No vector workload exists.** Gauntlet's graph search is SQLite FTS5
with BM25 (`plugins/gauntlet/src/gauntlet/search.py`) and stores no
embeddings. memory-palace's `data/indexes/embeddings.yaml` has been
empty since 1.5.0, and its default provider is `none`. tome's
`retrieval/semantic.py` ranks one session's findings, tens of items,
and nothing outside its tests calls it. Without
`sentence_transformers`, absent on this machine, it embeds by hashing
each word into one of 16 buckets. That keeps a weak word-overlap
signal and no meaning beyond it.

**The largest corpus is small enough for exact search.** This
repository's gauntlet graph holds 30,980 nodes. Exact top-10 search over
384-dimension float32 vectors, measured on this machine with numpy
2.5.5:

| Vectors | numpy exact | pure Python exact | Matrix size |
|---------|-------------|-------------------|-------------|
| 1,000 | 0.04 ms | 10.4 ms | 1.5 MB |
| 31,000 | 0.62 ms | 289 ms | 47.6 MB |
| 100,000 | 1.49 ms | not run | 154 MB |
| 1,000,000 | 12.3 ms | not run | 1.5 GB |

Exact search returns recall 1.0 by construction. Up to 100,000
vectors it answers in under 2 ms, and an index there buys this
repository nothing but lost recall. At a million vectors the trade
becomes real: PRISM's best case is 3 ms at 95% recall against 12 ms
exact here, though on other hardware and dimensions. Memory binds
before latency does: 1.5 GB at a million vectors. The academic
channel found no paper giving an ANN-versus-exact break-even size at
10^4 to 10^6 vectors. The benchmark above is the evidence for that
range. It times `matrix @ query` plus `argpartition` over random unit
vectors, averaged over 20 queries. It measures the scan alone. Loading
the matrix and embedding the query in a short-lived hook process cost
extra and were not timed.

**A server is out of bounds.** No plugin runs PostgreSQL, and hooks are
stdlib-only on Python 3.9. Requiring a PostgreSQL 18 server with a
C extension would add an install step to every plugin that touched it.

## If semantic code search is ever wanted

Settle first whether dense retrieval beats lexical search for this
repository's queries. The choice of index comes after. The
evidence is mixed. CoIR (ACL 2025) puts the best dense model about 26
nDCG@10 points above BM25 on curated queries. RepoPremium (arXiv
2611.20455, unreviewed preprint) finds the gap shrinks to 0.03 to 0.13
once BM25 indexes whole files, and that adding LLM-written identifiers
to the query lets BM25 match dense on every Python pool. Agent
Retrieval Bench (arXiv 2607.24882, unreviewed) finds small embedders
barely beat BM25, while a non-embedding repo map beats most of them.

If that question ever resolves toward dense, the path is exact numpy
search in-process, or `sqlite-vec` (embedded, no server, pre-v1) when
the vectors must live beside gauntlet's SQLite graph. Revisit an ANN
index only past about a million vectors.

## Coverage gaps

Reddit returned 404 and 429 for all three subreddits, and Semantic
Scholar rate-limited 14 of 16 queries. Tome marked the discourse and
academic channels degraded and gave the frontier verdict
`INCONCLUSIVE`. That verdict concerns claims of absence. The conclusion
above comes from measured local scale and the vendor's own
documentation, and the missing sources could change neither. The
second search pass was therefore not spent.
