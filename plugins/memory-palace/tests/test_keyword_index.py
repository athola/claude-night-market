"""Tests for keyword indexing functionality."""

from pathlib import Path

import pytest
import yaml

from memory_palace.corpus.keyword_index import KeywordIndexer


@pytest.fixture
def temp_corpus_dir(tmp_path):
    """Create temporary corpus directory with sample entries."""
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()

    # Create sample knowledge entry
    sample_entry = """---
title: Franklin Protocol - Learning Algorithms
tags: [learning, machine-learning, deliberate-practice, feedback-loops]
palace: Learning Techniques
district: Historical Methods
maturity: evergreen
---

# Franklin Protocol

Benjamin Franklin's learning method embodies **gradient descent**.
Compare output to exemplar, calculate error, adjust parameters, iterate.

This method demonstrates Gradient Descent principles applied to human learning.

## Key Concepts

- Feature extraction
- Deliberate delay
- Reconstruction from memory
- Error calculation
- Parameter update
"""

    (corpus_dir / "franklin-protocol.md").write_text(sample_entry)

    # Create another sample entry
    sample_entry_2 = """---
title: KonMari Method - Knowledge Tidying
tags: [konmari, tidying, curation, philosophy]
palace: Governance Techniques
district: Curation Philosophy
maturity: evergreen
---

# KonMari Method

Marie Kondo's approach to decluttering, adapted for knowledge governance.

Does it spark joy? The question of what to keep.
"""

    (corpus_dir / "konmari-method.md").write_text(sample_entry_2)

    return corpus_dir


@pytest.fixture
def temp_index_dir(tmp_path):
    """Create temporary index directory."""
    index_dir = tmp_path / "indexes"
    index_dir.mkdir()
    return index_dir


class TestKeywordIndexer:
    """Test suite for KeywordIndexer."""

    TOTAL_ENTRIES_EXPECTED = 2

    def test_initialization(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test indexer initialization."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        assert indexer.corpus_dir == Path(temp_corpus_dir)
        assert indexer.index_dir == Path(temp_index_dir)
        assert indexer.index_file == Path(temp_index_dir) / "keyword-index.yaml"

    def test_extract_keywords_from_entry(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test keyword extraction from a single entry."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        entry_path = temp_corpus_dir / "franklin-protocol.md"
        keywords = indexer.extract_keywords(entry_path)

        # Should extract from tags
        assert "learning" in keywords
        assert "machine-learning" in keywords
        assert "deliberate-practice" in keywords

        # Should extract from metadata
        assert "franklin protocol" in keywords or "franklin" in keywords

        # Should extract key concepts from content
        # "gradient descent" appears in the content
        assert "gradient" in keywords or "descent" in keywords

    def test_non_string_metadata_does_not_abort_the_build(
        self, temp_corpus_dir, temp_index_dir
    ) -> None:
        """A YAML year tag or a numeric palace is indexed, not a crash."""
        (temp_corpus_dir / "release.md").write_text(
            "---\ntitle: Release notes\ntags: [2024, python]\n"
            "palace: 2024\ndistrict: 7\n---\n# Heading\n"
        )
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )
        keywords = indexer.extract_keywords(temp_corpus_dir / "release.md")
        assert {"2024", "python"} <= set(keywords)
        indexer.build_index(save=False)

    def test_build_index(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test building the full keyword index."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        indexer.build_index()

        # Check index file was created
        assert indexer.index_file.exists()

        # Load and validate index structure
        with open(indexer.index_file) as f:
            index = yaml.safe_load(f)

        assert "entries" in index
        assert "keywords" in index
        assert "metadata" in index

        # Should have indexed both entries
        assert len(index["entries"]) == self.TOTAL_ENTRIES_EXPECTED

        # Check entry structure
        for entry_data in index["entries"].values():
            assert "file" in entry_data
            assert "keywords" in entry_data
            assert "title" in entry_data
            assert "tags" in entry_data

        # Check reverse keyword index
        assert len(index["keywords"]) > 0

        # Keywords should map to entry IDs
        for entry_ids in index["keywords"].values():
            assert isinstance(entry_ids, list)
            assert len(entry_ids) > 0

    def test_keyword_deduplication(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test that keywords are deduplicated and normalized."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        entry_path = temp_corpus_dir / "franklin-protocol.md"
        keywords = indexer.extract_keywords(entry_path)

        # Keywords should be unique
        assert len(keywords) == len(set(keywords))

        # Keywords should be lowercase
        assert all(k.islower() for k in keywords)

    def test_search_by_keyword(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test searching the index by keyword."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        indexer.build_index()

        # Search for a keyword
        results = indexer.search("learning")

        assert len(results) > 0
        assert any("franklin" in r["file"].lower() for r in results)

    def test_search_multiple_keywords(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test searching with multiple keywords (AND logic)."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        indexer.build_index()

        # "learning" and "gradient" share an entry; "tidying" is only in
        # another one, so AND leaves nothing where OR would match both.
        both = indexer.search(["learning", "gradient"])
        split = indexer.search(["learning", "tidying"])

        assert [r["entry_id"] for r in both] == ["franklin-protocol"]
        assert split == []

    def test_search_no_results(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test searching for non-existent keyword."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        indexer.build_index()

        # Search for keyword that doesn't exist
        results = indexer.search("quantum-physics")

        assert len(results) == 0

    def test_load_existing_index(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test loading an existing index from disk."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        # Build and save index
        indexer.build_index()

        # Create new indexer instance and load
        indexer2 = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        indexer2.load_index()

        # Should be able to search without rebuilding
        results = indexer2.search("learning")
        assert len(results) > 0

    def test_metadata_tracking(self, temp_corpus_dir, temp_index_dir) -> None:
        """Test that index metadata is tracked correctly."""
        indexer = KeywordIndexer(
            corpus_dir=str(temp_corpus_dir), index_dir=str(temp_index_dir)
        )

        indexer.build_index()

        with open(indexer.index_file) as f:
            index = yaml.safe_load(f)

        metadata = index["metadata"]
        assert "total_entries" in metadata
        assert "total_keywords" in metadata
        assert "last_updated" in metadata
        assert metadata["total_entries"] == self.TOTAL_ENTRIES_EXPECTED
        assert metadata["total_keywords"] > 0


class TestTopicFieldIsIndexed:
    """Feature: auto-captured research is findable by its own topic words.

    The capture hooks write ``topic:``; only hand-authored notes write
    ``title:``. A reader that knows one and not the other indexes almost
    nothing from frontmatter, and the corpus quietly retrieves on body
    headings alone.
    """

    def test_topic_words_become_keywords(self, tmp_path) -> None:
        """Scenario: a capture is findable by a word only its topic carries."""
        corpus = tmp_path / "corpus"
        corpus.mkdir()
        index = tmp_path / "index"
        index.mkdir()
        (corpus / "capture.md").write_text(
            '---\ntopic: "Search Results for mtime staleness"\n'
            "source_type: webfetch\n---\n\n# Results\n\nUnrelated prose.\n"
        )

        indexer = KeywordIndexer(corpus_dir=str(corpus), index_dir=str(index))
        keywords = indexer.extract_keywords(corpus / "capture.md")

        assert "mtime" in keywords
        assert "staleness" in keywords

    def test_title_still_wins_when_both_are_present(self, tmp_path) -> None:
        """Scenario: adding the alias does not displace the original field."""
        corpus = tmp_path / "corpus"
        corpus.mkdir()
        index = tmp_path / "index"
        index.mkdir()
        (corpus / "both.md").write_text(
            "---\ntitle: Curated Heading\ntopic: Captured Phrase\n---\n\n# X\n\ny\n"
        )

        indexer = KeywordIndexer(corpus_dir=str(corpus), index_dir=str(index))
        keywords = indexer.extract_keywords(corpus / "both.md")

        assert "curated" in keywords
        assert "captured" in keywords
