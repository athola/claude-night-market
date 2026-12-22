"""Tests for KnowledgeStore persistence and query."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gauntlet.knowledge_store import KnowledgeStore
from gauntlet.models import KnowledgeEntry

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_entry(**overrides: object) -> KnowledgeEntry:
    fields: dict[str, object] = {
        "id": overrides.pop("entry_id", "ke-001"),
        "category": "business_logic",
        "module": "billing",
        "concept": "Test concept",
        "detail": "Test detail",
        "difficulty": 2,
        "extracted_at": "2026-01-01T00:00:00",
        "source": "code",
        "related_files": [],
        "tags": [],
        "consumers": [],
    }
    fields.update(overrides)
    return KnowledgeEntry(**fields)


# ---------------------------------------------------------------------------
# Feature: Loading the knowledge store
# ---------------------------------------------------------------------------


class TestLoad:
    """
    Feature: Loading persisted knowledge entries

    As a gauntlet plugin
    I want to load knowledge entries from disk
    So that challenge generation has a stable knowledge base to draw from
    """

    @pytest.mark.unit
    def test_load_empty_returns_empty_list(self, tmp_gauntlet_dir: Path):
        """
        Scenario: Loading when no knowledge.json exists
        Given a fresh .gauntlet/ directory with no knowledge.json
        When load() is called
        Then an empty list is returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.load()

        assert result == []

    @pytest.mark.unit
    def test_load_with_annotations_includes_curated_entries(
        self,
        tmp_gauntlet_dir: Path,
        sample_annotation: Path,
    ):
        """
        Scenario: Loading with annotations enabled
        Given a .gauntlet/ directory with a YAML annotation file
        When load(include_annotations=True) is called
        Then the curated entry from the annotation is included
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.load(include_annotations=True)

        assert len(result) == 1
        entry = result[0]
        assert entry.source == "curated"
        assert entry.module == "auth"
        assert entry.concept == "Token expiry rationale"

    @pytest.mark.unit
    def test_load_without_annotations_excludes_curated_entries(
        self,
        tmp_gauntlet_dir: Path,
        sample_annotation: Path,
    ):
        """
        Scenario: Loading without annotations
        Given a .gauntlet/ directory with a YAML annotation file but no knowledge.json
        When load() is called (default, no annotations)
        Then curated entries are not included
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.load()

        assert result == []


# ---------------------------------------------------------------------------
# Feature: Saving and loading entries
# ---------------------------------------------------------------------------


class TestSaveAndLoad:
    """
    Feature: Roundtrip persistence

    As a gauntlet plugin
    I want to save entries to disk and reload them
    So that knowledge survives between sessions
    """

    @pytest.mark.unit
    def test_save_and_load_roundtrip(self, tmp_gauntlet_dir: Path):
        """
        Scenario: Single entry roundtrip
        Given one KnowledgeEntry in memory
        When save() is called and then load() is called
        Then the same entry is returned with identical fields
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        original = _make_entry(
            tags=["billing"], related_files=["src/billing/proration.py"]
        )

        store.save([original])
        loaded = store.load()

        assert len(loaded) == 1
        assert loaded[0].id == original.id
        assert loaded[0].category == original.category
        assert loaded[0].module == original.module
        assert loaded[0].tags == original.tags
        assert loaded[0].related_files == original.related_files

    @pytest.mark.unit
    def test_merge_automated_and_curated_returns_both_sources(
        self,
        tmp_gauntlet_dir: Path,
        sample_annotation: Path,
    ):
        """
        Scenario: Automated + curated entries both present
        Given a knowledge.json with one automated entry
        And an annotations/ directory with one curated YAML file
        When load(include_annotations=True) is called
        Then both entries are returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        automated = _make_entry(entry_id="ke-auto-001")
        store.save([automated])

        result = store.load(include_annotations=True)

        assert len(result) == 2
        sources = {e.source for e in result}
        assert "code" in sources
        assert "curated" in sources


# ---------------------------------------------------------------------------
# Feature: Curated entry ID generation
# ---------------------------------------------------------------------------


class TestCuratedEntryId:
    """
    Feature: Stable IDs for curated annotations

    As a gauntlet plugin
    I want curated entries to have deterministic IDs
    So that references remain stable across reloads
    """

    @pytest.mark.unit
    def test_curated_entry_id_has_expected_prefix(
        self,
        tmp_gauntlet_dir: Path,
        sample_annotation: Path,
    ):
        """
        Scenario: Curated ID prefix
        Given a YAML annotation file
        When load(include_annotations=True) is called
        Then the entry id starts with 'curated-'
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.load(include_annotations=True)

        assert result[0].id.startswith("curated-")


# ---------------------------------------------------------------------------
# Feature: Querying the knowledge store
# ---------------------------------------------------------------------------


class TestQuery:
    """
    Feature: Filtering knowledge entries

    As a gauntlet plugin
    I want to filter entries by file, category, tag, and difficulty
    So that challenge generation targets the right knowledge
    """

    @pytest.mark.unit
    def test_query_by_files_matches_module(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Filter by file matching module name
        Given a knowledge base with entries in different modules
        When query(files=['billing']) is called
        Then only entries whose module equals 'billing' are returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query(files=["billing"])

        assert len(result) >= 1
        for entry in result:
            assert entry.module == "billing" or "billing" in entry.related_files

    @pytest.mark.unit
    def test_query_by_files_matches_related_files(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Filter by file matching related_files list
        Given a knowledge base entry with related_files=['src/billing/proration.py']
        When query(files=['src/billing/proration.py']) is called
        Then that entry is returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query(files=["src/billing/proration.py"])

        assert len(result) >= 1
        ids = [e.id for e in result]
        assert "ke-001" in ids

    @pytest.mark.unit
    def test_query_by_files_excludes_non_matching(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Filter by file excludes unrelated entries
        Given a knowledge base with entries in billing, core, and auth modules
        When query(files=['billing']) is called
        Then entries from core and auth are not returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query(files=["billing"])

        modules = {e.module for e in result}
        assert "core" not in modules
        assert "auth" not in modules

    @pytest.mark.unit
    def test_query_by_category_filters_correctly(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Filter by category
        Given a knowledge base with entries in multiple categories
        When query(categories=['architecture']) is called
        Then only architecture entries are returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query(categories=["architecture"])

        assert len(result) >= 1
        for entry in result:
            assert entry.category == "architecture"

    @pytest.mark.unit
    def test_query_by_tags_filters_by_intersection(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Filter by tags using intersection
        Given a knowledge base where one entry has tags=['billing', 'subscription']
        When query(tags=['billing']) is called
        Then entries containing 'billing' in their tags are returned
        And entries without 'billing' in their tags are excluded
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query(tags=["billing"])

        assert len(result) >= 1
        for entry in result:
            assert "billing" in entry.tags

    @pytest.mark.unit
    def test_query_returns_all_when_no_filters(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Query with no filters
        Given a knowledge base with 3 entries
        When query() is called with no filter arguments
        Then all 3 entries are returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query()

        assert len(result) == 3

    @pytest.mark.unit
    def test_query_by_difficulty_range(
        self,
        tmp_gauntlet_dir: Path,
        sample_knowledge_base: Path,
    ):
        """
        Scenario: Filter by difficulty range
        Given a knowledge base with entries at difficulty 2, 3, and 2
        When query(min_difficulty=3, max_difficulty=4) is called
        Then only the difficulty-3 entry is returned
        """
        store = KnowledgeStore(tmp_gauntlet_dir)
        result = store.query(min_difficulty=3, max_difficulty=4)

        assert len(result) == 1
        assert result[0].difficulty == 3


# ---------------------------------------------------------------------------
# Malformed stores: one bad entry must not cost the rest
# ---------------------------------------------------------------------------


def _good_dict(entry_id: str) -> dict[str, object]:
    return _make_entry(entry_id=entry_id).to_dict()


@pytest.mark.unit
def test_one_malformed_entry_does_not_drop_the_others(tmp_path: Path) -> None:
    bad_difficulty = {**_good_dict("ke-bad"), "difficulty": 9}
    missing_key = {"id": "ke-partial"}
    (tmp_path / "knowledge.json").write_text(
        json.dumps([_good_dict("ke-1"), bad_difficulty, missing_key, "text", 3])
    )
    ids = [e.id for e in KnowledgeStore(tmp_path).load()]
    assert ids == ["ke-1"]


@pytest.mark.unit
def test_a_store_that_is_not_a_list_loads_as_empty(tmp_path: Path) -> None:
    (tmp_path / "knowledge.json").write_text('{"id": "ke-1"}')
    assert KnowledgeStore(tmp_path).load() == []


@pytest.mark.unit
def test_corrupt_json_is_reported(tmp_path: Path, capsys) -> None:
    (tmp_path / "knowledge.json").write_text("{not json")
    assert KnowledgeStore(tmp_path).load() == []
    assert "knowledge.json" in capsys.readouterr().err


@pytest.mark.unit
def test_a_string_related_files_is_one_file_not_its_characters() -> None:
    entry = _make_entry(related_files="billing/tax.py", tags="money")
    assert entry.related_files == ["billing/tax.py"]
    assert entry.tags == ["money"]


@pytest.mark.unit
def test_a_string_related_files_does_not_match_a_substring(tmp_path: Path) -> None:
    pytest.importorskip("yaml")
    annotations = tmp_path / "annotations"
    annotations.mkdir()
    (annotations / "a.yaml").write_text(
        "module: billing\nconcept: c\nrelated_files: billing/tax.py\n"
    )
    store = KnowledgeStore(tmp_path)
    assert store.query(files=["tax"]) == []
    assert len(store.query(files=["billing/tax.py"])) == 1


@pytest.mark.unit
@pytest.mark.parametrize("value", [3, {"a": 1}, [1, 2]])
def test_a_non_list_related_files_is_rejected(value: object) -> None:
    with pytest.raises(TypeError):
        _make_entry(related_files=value)


@pytest.mark.unit
def test_dropped_entries_are_counted_on_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A schema mismatch must not read as an empty knowledge base."""
    path = tmp_path / "knowledge.json"
    path.write_text(json.dumps([{"id": "a"}, "not an entry"]))
    assert KnowledgeStore(tmp_path).load() == []
    err = capsys.readouterr().err
    assert err.count("\n") == 1
    assert "skipped 2 invalid entries" in err
    assert str(path) in err
    assert "KeyError('category')" in err


@pytest.mark.unit
def test_a_knowledge_file_that_is_not_a_list_is_reported(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "knowledge.json").write_text('{"entries": []}')
    assert KnowledgeStore(tmp_path).load() == []
    assert "expected a list, found dict" in capsys.readouterr().err


@pytest.mark.unit
def test_valid_entries_load_silently(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    store = KnowledgeStore(tmp_path)
    store.save([_make_entry()])
    assert len(store.load()) == 1
    assert capsys.readouterr().err == ""
