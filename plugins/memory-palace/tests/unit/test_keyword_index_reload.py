"""The keyword index is parsed once per change, not once per lookup.

``CacheLookup.get_entry_content`` reloaded the 3.5 MB YAML index for
every entry it fetched, so marginal-value checks went quadratic (400
entries took 13.6 s). The research interceptor is a fresh process per
WebFetch and parsed it every time. The indexer now keeps the file's
stamp, and a JSON copy beside it for the next process.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pytest
import yaml

from memory_palace.corpus import keyword_index
from memory_palace.corpus.cache_lookup import CacheLookup
from memory_palace.corpus.keyword_index import KeywordIndexer

INDEX = {
    "entries": {"e1": {"file": "corpus/e1.md", "keywords": ["alpha"], "title": "E1"}},
    "keywords": {"alpha": ["e1"]},
    "metadata": {"total_entries": 1},
}


@pytest.fixture
def parses(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    """Count every YAML parse the indexer makes."""
    calls: list[int] = []
    real_load, real_safe = yaml.load, yaml.safe_load

    def load(*args: object, **kwargs: object) -> object:
        calls.append(1)
        return real_load(*args, **kwargs)

    def safe_load(*args: object, **kwargs: object) -> object:
        calls.append(1)
        return real_safe(*args, **kwargs)

    monkeypatch.setattr(keyword_index.yaml, "load", load)
    monkeypatch.setattr(keyword_index.yaml, "safe_load", safe_load)
    return calls


def _indexer(tmp_path: Path, index: dict) -> KeywordIndexer:
    index_dir = tmp_path / "indexes"
    index_dir.mkdir(exist_ok=True)
    (index_dir / "keyword-index.yaml").write_text(yaml.safe_dump(index))
    return KeywordIndexer(str(tmp_path / "corpus"), str(index_dir))


def test_an_unchanged_index_is_parsed_once(tmp_path: Path, parses: list[int]) -> None:
    indexer = _indexer(tmp_path, INDEX)
    for _ in range(5):
        indexer.load_index()
    assert indexer.index == INDEX
    assert len(parses) == 1


def test_a_new_process_reads_the_json_copy(tmp_path: Path, parses: list[int]) -> None:
    first = _indexer(tmp_path, INDEX)
    first.load_index()
    second = KeywordIndexer(str(tmp_path / "corpus"), str(tmp_path / "indexes"))
    second.load_index()
    assert second.index == INDEX
    assert len(parses) == 1


def test_a_rewritten_index_is_parsed_again(tmp_path: Path, parses: list[int]) -> None:
    indexer = _indexer(tmp_path, INDEX)
    indexer.load_index()
    changed = {**INDEX, "metadata": {"total_entries": 2, "note": "rewritten"}}
    index_file = tmp_path / "indexes" / "keyword-index.yaml"
    index_file.write_text(yaml.safe_dump(changed))
    os.utime(index_file, ns=(1, 1))
    indexer.load_index()
    assert indexer.index == changed
    fresh = KeywordIndexer(str(tmp_path / "corpus"), str(tmp_path / "indexes"))
    fresh.load_index()
    assert fresh.index == changed


def test_an_index_json_cannot_hold_keeps_no_copy(tmp_path: Path) -> None:
    """A YAML date would come back from JSON as a string."""
    dated = {**INDEX, "metadata": {"built": date(2026, 12, 20)}}
    _indexer(tmp_path, dated).load_index()
    fresh = KeywordIndexer(str(tmp_path / "corpus"), str(tmp_path / "indexes"))
    fresh.load_index()
    assert fresh.index["metadata"]["built"] == date(2026, 12, 20)
    assert not list((tmp_path / "indexes").glob("*.json"))


def test_load_after_build_reads_the_file_again(tmp_path: Path) -> None:
    """build_index without save replaces the index; load_index restores the file."""
    indexer = _indexer(tmp_path, INDEX)
    indexer.load_index()
    (tmp_path / "corpus").mkdir()
    indexer.build_index(save=False)
    indexer.load_index()
    assert indexer.index == INDEX


def test_fetching_many_entries_parses_the_index_once(
    tmp_path: Path, parses: list[int]
) -> None:
    """get_entry_content reloaded the index per entry: 400 entries, 400 parses."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    entries = {}
    for n in range(20):
        (corpus / f"e{n}.md").write_text(f"# E{n}\n")
        entries[f"e{n}"] = {"file": f"corpus/e{n}.md", "keywords": ["alpha"]}
    _indexer(tmp_path, {"entries": entries, "keywords": {}, "metadata": {}})
    lookup = CacheLookup(str(corpus), str(tmp_path / "indexes"))
    texts = [lookup.get_entry_content(f"e{n}") for n in range(20)]
    assert texts == [f"# E{n}\n" for n in range(20)]
    assert len(parses) == 1
