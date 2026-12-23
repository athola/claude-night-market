"""Tests for unified cache lookup functionality."""

from pathlib import Path

import pytest

from memory_palace.corpus.cache_lookup import CacheLookup
from memory_palace.corpus.embedding_index import (
    EmbeddingDimensionError,
    EmbeddingIndex,
)
from memory_palace.corpus.keyword_index import KeywordIndexer
from memory_palace.corpus.query_templates import QueryTemplateManager

# Constants for match score thresholds
STRONG_MATCH_THRESHOLD = 0.6


@pytest.fixture
def temp_corpus_dir(tmp_path):
    """Create temporary corpus directory with sample entries."""
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()

    # Create detailed knowledge entry
    franklin_entry = """---
title: Franklin Protocol - Learning Algorithms
tags: [learning, machine-learning, deliberate-practice, feedback-loops]
palace: Learning Techniques
district: Historical Methods
maturity: evergreen
queries:
  - How to improve writing skills systematically?
  - What is gradient descent for learning?
  - How did Benjamin Franklin learn?
  - Best practices for deliberate practice
---

# Franklin Protocol

Benjamin Franklin's learning method embodies **gradient descent**.
This demonstrates Machine Learning principles applied to human learning.

## Key Concepts

- Feature extraction
- Deliberate delay
- Error calculation
"""

    (corpus_dir / "franklin-protocol.md").write_text(franklin_entry)

    # Create another entry
    konmari_entry = """---
title: KonMari Method - Knowledge Tidying
tags: [konmari, tidying, curation, philosophy, decluttering]
palace: Governance Techniques
district: Curation Philosophy
maturity: evergreen
queries:
  - How to declutter knowledge base?
  - What is the KonMari method?
  - How to decide what to keep?
  - Philosophy of tidying
---

# KonMari Method

Marie Kondo's approach to **decluttering**.
Does it spark joy? The question of what to keep.
"""

    (corpus_dir / "konmari-method.md").write_text(konmari_entry)

    return corpus_dir


@pytest.fixture
def temp_index_dir(tmp_path):
    """Create temporary index directory."""
    index_dir = tmp_path / "indexes"
    index_dir.mkdir()
    return index_dir


@pytest.fixture
def cache_lookup(temp_corpus_dir, temp_index_dir):
    """Create and initialize CacheLookup instance."""
    lookup = CacheLookup(corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir))
    # Build indexes
    lookup.build_indexes()
    return lookup


class TestCacheLookup:
    """Test suite for CacheLookup."""

    def test_initialization(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test cache lookup initialization."""
        lookup = CacheLookup(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        assert lookup.corpus_dir == Path(temp_corpus_dir)
        assert lookup.index_dir == Path(temp_index_dir)
        assert isinstance(lookup.keyword_indexer, KeywordIndexer)
        assert isinstance(lookup.query_manager, QueryTemplateManager)

    def test_build_indexes(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test building both indexes."""
        lookup = CacheLookup(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        lookup.build_indexes()

        # Verify both index files exist
        keyword_index = temp_index_dir / "keyword-index.yaml"
        query_index = temp_index_dir / "query-templates.yaml"

        assert keyword_index.exists()
        assert query_index.exists()

    def test_search_by_keywords(self, cache_lookup) -> None:
        """Test search using keywords only."""
        results = cache_lookup.search(query="learning machine", mode="keywords")

        assert len(results) > 0
        assert any("franklin" in r["entry_id"].lower() for r in results)

    def test_search_by_query_templates(self, cache_lookup) -> None:
        """Test search using query templates only."""
        results = cache_lookup.search(
            query="how to improve writing skills", mode="queries"
        )

        assert len(results) > 0
        assert any("franklin" in r["entry_id"].lower() for r in results)

    def test_search_unified(self, cache_lookup) -> None:
        """Test unified search combining both approaches."""
        results = cache_lookup.search(
            query="improve writing systematically", mode="unified"
        )

        assert len(results) > 0

        # Should have match scores
        for result in results:
            assert "match_score" in result
            assert 0.0 <= result["match_score"] <= 1.0

    def test_match_score_classification(self, cache_lookup) -> None:
        """Test that match scores are correctly classified."""
        # Strong match: query directly addresses indexed query
        strong_results = cache_lookup.search(
            query="how to improve writing skills systematically",
            mode="unified",
        )

        # Should have at least one strong match
        # Query template matching provides good semantic similarity
        assert len(strong_results) > 0
        assert any(r["match_score"] >= STRONG_MATCH_THRESHOLD for r in strong_results)

        # Partial match: some keywords match
        partial_results = cache_lookup.search(
            query="learning techniques", mode="unified"
        )

        # Should have partial matches
        assert len(partial_results) > 0

    def test_result_ranking(self, cache_lookup) -> None:
        """Test that results are ranked by match score."""
        results = cache_lookup.search(
            query="learning gradient descent machine", mode="unified"
        )

        # Results should be sorted by match_score (highest first)
        scores = [r["match_score"] for r in results]
        assert scores == sorted(scores, reverse=True)

    def test_get_entry_content(self, cache_lookup) -> None:
        """Test retrieving full entry content."""
        # First search for an entry
        results = cache_lookup.search(query="franklin learning", mode="unified")

        assert len(results) > 0

        # Get full content
        entry_id = results[0]["entry_id"]
        content = cache_lookup.get_entry_content(entry_id)

        assert isinstance(content, str)
        assert "Franklin Protocol" in content
        assert "gradient descent" in content.lower()

    def test_get_entry_metadata(self, cache_lookup) -> None:
        """Test retrieving entry metadata."""
        results = cache_lookup.search(query="franklin", mode="keywords")

        assert len(results) > 0

        # Get metadata
        entry_id = results[0]["entry_id"]
        metadata = cache_lookup.get_entry_metadata(entry_id)

        assert isinstance(metadata, dict)
        assert "title" in metadata
        assert "tags" in metadata
        assert "maturity" in metadata

    def test_search_no_results(self, cache_lookup) -> None:
        """Test search with no matching results."""
        results = cache_lookup.search(
            query="quantum physics black holes", mode="unified"
        )

        assert len(results) == 0

    def test_load_existing_indexes(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test loading previously built indexes."""
        # Build indexes with first instance
        lookup1 = CacheLookup(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )
        lookup1.build_indexes()

        # Create new instance and load
        lookup2 = CacheLookup(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        # Should be able to search without rebuilding
        results = lookup2.search(query="learning", mode="keywords")
        assert len(results) > 0

    def test_match_score_thresholds(self, cache_lookup) -> None:
        """Test filtering by match score threshold.

        "learning" is one of the fixture entry's tags, so its keyword
        coverage is 1.0 and the unified score is 1.0: a full keyword match
        stays strong however weak the embedding hit beside it. The
        query-only score for the same entry is about 0.23, which is the
        one a floor between 0.2 and 0.8 separates.
        """
        unified = cache_lookup.search(query="learning", mode="unified")
        assert [r["entry_id"] for r in unified] == ["franklin-protocol"]
        assert unified[0]["match_score"] == 1.0
        strong = cache_lookup.search(query="learning", mode="unified", min_score=0.8)
        assert [r["entry_id"] for r in strong] == ["franklin-protocol"]

        queries = cache_lookup.search(query="learning", mode="queries")
        assert queries[0]["match_score"] < 0.8
        assert (
            cache_lookup.search(query="learning", mode="queries", min_score=0.8) == []
        )
        kept = cache_lookup.search(query="learning", mode="queries", min_score=0.2)
        assert [r["entry_id"] for r in kept] == ["franklin-protocol"]

    def test_multiple_keyword_search(self, cache_lookup) -> None:
        """Test searching with multiple keywords (AND logic)."""
        results = cache_lookup.search(query=["learning", "deliberate"], mode="keywords")

        # Should find entries containing both keywords
        assert len(results) > 0
        assert any("franklin" in r["entry_id"].lower() for r in results)

    def test_empty_query_handling(self, cache_lookup) -> None:
        """Test handling of empty queries."""
        results = cache_lookup.search(query="", mode="unified")

        # Empty query should return no results
        assert len(results) == 0

    def test_result_deduplication(self, cache_lookup) -> None:
        """Test that results are deduplicated across search methods."""
        results = cache_lookup.search(query="learning machine franklin", mode="unified")

        # Each entry should appear only once
        entry_ids = [r["entry_id"] for r in results]
        assert len(entry_ids) == len(set(entry_ids))

    def test_embedding_toggle_includes_results(
        self,
        temp_corpus_dir,
        temp_index_dir,
        monkeypatch,
    ) -> None:
        """Embedding toggle should honor env provider and return embedding hits."""
        monkeypatch.setenv("MEMORY_PALACE_EMBEDDINGS_PROVIDER", "hash")
        lookup = CacheLookup(
            corpus_dir=str(temp_corpus_dir),
            index_dir=str(temp_index_dir),
            embedding_provider="env",
        )
        lookup.build_indexes()

        assert isinstance(lookup.embedding_index, EmbeddingIndex)
        assert lookup.embedding_index.provider == "hash"

        lookup.embedding_index.entries = {"franklin-protocol": [0.1] * 16}

        results = lookup.search(query="gradient descent", mode="embeddings")

        assert results
        assert results[0]["source"] == "embeddings"


class TestEmbeddingScore:
    """The score a caller sees for an embedding hit comes from the merge alone."""

    def test_embedding_hit_is_scored_by_the_merge(
        self, temp_corpus_dir, temp_index_dir
    ) -> None:
        """A 0.9 cosine hit is reported as 0.7 * 0.9, and the raw result claims no score."""
        lookup = CacheLookup(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        class FakeEmbeddings:
            def search(self, _query: str) -> list[tuple[str, float]]:
                return [("e1", 0.9)]

        lookup.embedding_index = FakeEmbeddings()
        lookup.keyword_indexer.index = {
            "entries": {"e1": {"title": "T", "file": "c/e1.md"}},
            "keywords": {},
        }
        raw = lookup._search_embeddings("anything")
        assert "match_score" not in raw[0]
        assert "match_strength" not in raw[0]
        result = lookup.search("anything", mode="embeddings")[0]
        assert result["match_score"] == pytest.approx(0.63)
        assert result["match_strength"] == "partial"


class TestMismatchedEmbeddingDimensions:
    """Vectors from two embedding spaces are not comparable."""

    def test_dot_refuses_vectors_of_different_lengths(self) -> None:
        """Truncating to the shorter vector ranked noise."""
        with pytest.raises(ValueError, match="dimension"):
            EmbeddingIndex._dot([1.0] * 16, [1.0] * 384)

    def test_lookup_falls_back_to_keywords_on_a_dimension_mismatch(
        self, cache_lookup, tmp_path
    ) -> None:
        """A 384-dim local store queried with 16-dim hash vectors scores nothing."""
        index = EmbeddingIndex(str(tmp_path / "embeddings.yaml"), provider="hash")
        index.entries = {"some-entry": [0.05] * 384}
        cache_lookup.embedding_index = index

        results = cache_lookup.search("learning machine", mode="unified")

        assert results
        assert all(r.get("entry_id") != "some-entry" for r in results)

    def test_dot_raises_the_dimension_error_type(self) -> None:
        """The lookup catches this type and no other ValueError."""
        with pytest.raises(EmbeddingDimensionError):
            EmbeddingIndex._dot([1.0] * 16, [1.0] * 384)

    def test_lookup_warns_on_a_dimension_mismatch(
        self, cache_lookup, tmp_path, caplog
    ) -> None:
        """The mismatch is logged, not silently dropped."""
        index = EmbeddingIndex(str(tmp_path / "embeddings.yaml"), provider="hash")
        index.entries = {"some-entry": [0.05] * 384}
        cache_lookup.embedding_index = index

        with caplog.at_level("WARNING"):
            assert cache_lookup._search_embeddings("learning machine") == []
        assert "embedding search skipped" in caplog.text

    def test_other_value_error_from_the_provider_propagates(
        self, cache_lookup, tmp_path, monkeypatch
    ) -> None:
        """Only the dimension mismatch is a known fallback case."""
        index = EmbeddingIndex(str(tmp_path / "embeddings.yaml"), provider="hash")
        index.entries = {"some-entry": [0.05] * 16}

        def broken_embed(text: str) -> list[float]:
            raise ValueError("provider returned garbage")

        monkeypatch.setattr(index, "vectorize", broken_embed)
        cache_lookup.embedding_index = index

        with pytest.raises(ValueError, match="garbage"):
            cache_lookup._search_embeddings("learning machine")


class TestKeywordScoringReachesTheMatchThresholds:
    """Jaccard against an entry's keyword set kept every match weak.

    An entry carries dozens of keywords, so a query fully covered by one
    still scored under 0.1, and a single word the index had never seen
    reduced the AND search to nothing.
    """

    def _lookup(self, tmp_path):
        corpus = tmp_path / "staging"
        corpus.mkdir()
        (corpus / "asyncio.md").write_text(
            "---\ntitle: Asyncio task groups\ntags: [python, asyncio]\n---\n\n"
            "# Asyncio task groups\n\nStructured concurrency, cancellation, "
            "exception groups, timeouts, event loops and scheduling.\n"
        )
        lookup = CacheLookup(str(corpus), str(tmp_path / "indexes"))
        lookup.keyword_indexer.build_index()
        return lookup

    def test_a_fully_covered_query_is_a_strong_match(self, tmp_path) -> None:
        """Every query word in the entry scores as a strong match."""
        results = self._lookup(tmp_path).search("python asyncio", mode="keywords")
        assert results[0]["match_strength"] == "strong"

    def test_unseen_words_do_not_empty_a_natural_language_query(self, tmp_path) -> None:
        """A word the index never saw no longer empties the query."""
        results = self._lookup(tmp_path).search(
            "how does python asyncio work", mode="keywords"
        )
        assert results, "one unseen word dropped every match"
        assert 0.4 <= results[0]["match_score"] < 0.8

    def test_an_unrelated_note_does_not_remove_a_hit(self, tmp_path) -> None:
        """Each entry is scored by the query words it holds, not by all known."""
        corpus = tmp_path / "staging"
        corpus.mkdir()
        (corpus / "sqlite.md").write_text(
            "---\ntitle: SQLite vacuum\ntags: [sqlite]\n---\n\nbody\n"
        )
        lookup = CacheLookup(str(corpus), str(tmp_path / "indexes"))
        query = "sqlite vacuum latest rust"
        lookup.keyword_indexer.build_index()
        before = lookup.search(query, mode="keywords")
        assert [(r["entry_id"], r["match_score"]) for r in before] == [("sqlite", 0.5)]

        (corpus / "rust.md").write_text(
            "---\ntitle: Borrow checker\ntags: [rust]\n---\n\nbody\n"
        )
        lookup.keyword_indexer.build_index()
        after = lookup.search(query, mode="keywords")
        assert [(r["entry_id"], r["match_score"]) for r in after] == [
            ("sqlite", 0.5),
            ("rust", 0.25),
        ]

    def test_a_query_the_corpus_does_not_know_finds_nothing(self, tmp_path) -> None:
        """No known word means no match, not a weak one."""
        assert self._lookup(tmp_path).search("kubernetes helm", mode="keywords") == []
