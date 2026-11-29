"""Tests for InsightRegistry content-hash deduplication."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "scripts"))

from insight_registry import InsightRegistry
from insight_types import Finding, finding_hash


def _make_finding(**overrides) -> Finding:
    defaults = {
        "type": "Trend",
        "severity": "medium",
        "skill": "abstract:skill-auditor",
        "summary": "success rate dropped",
        "evidence": "data here",
        "recommendation": "investigate",
        "source": "trend_lens",
    }
    defaults.update(overrides)
    return Finding(**defaults)


@pytest.fixture()
def registry(tmp_path):
    return InsightRegistry(state_path=tmp_path / "insights_posted.json")


def test_new_finding_is_not_duplicate(registry):
    f = _make_finding()
    result = registry.check_local(f)
    assert result == "create"


def test_same_finding_is_duplicate(registry):
    f = _make_finding()
    registry.record_posted(f, "https://example.com/1")
    result = registry.check_local(f)
    assert result == "skip"


def test_different_finding_is_not_duplicate(registry):
    f1 = _make_finding(summary="dropped 92 to 71")
    f2 = _make_finding(summary="dropped 71 to 50")
    registry.record_posted(f1, "https://example.com/1")
    result = registry.check_local(f2)
    assert result == "create"


def test_stale_finding_can_repost(registry):
    f = _make_finding()
    registry.record_posted(f, "https://example.com/1")
    # Manually age the entry to 31 days

    h = finding_hash(f)
    registry._state["posted_hashes"][h]["posted_at"] = "2026-03-01"
    registry._save()
    result = registry.check_local(f)
    assert result == "create"


def test_state_persists_to_disk(tmp_path):
    path = tmp_path / "insights_posted.json"
    r1 = InsightRegistry(state_path=path)
    f = _make_finding()
    r1.record_posted(f, "https://example.com/1")

    r2 = InsightRegistry(state_path=path)
    assert r2.check_local(f) == "skip"


def test_snapshot_save_and_load(registry):
    snapshot = {"abstract:skill-auditor": {"success_rate": 40.0}}
    registry.save_snapshot(snapshot)
    loaded = registry.load_snapshot()
    assert loaded == snapshot


def test_empty_state_has_empty_snapshot(registry):
    loaded = registry.load_snapshot()
    assert loaded == {}


def test_record_posted_saves_metadata(registry):
    f = _make_finding(summary="test summary")
    registry.record_posted(f, "https://example.com/42")

    h = finding_hash(f)
    entry = registry._state["posted_hashes"][h]
    assert entry["url"] == "https://example.com/42"
    assert entry["type"] == "Trend"
    assert entry["summary"] == "test summary"
    assert "posted_at" in entry


def test_a_post_recorded_by_another_session_is_seen(tmp_path):
    """Two sessions stopping together must not post one finding twice.

    GIVEN two registries loaded from the same file, as two Stop hooks are
    WHEN the first records a post
    THEN the second, loaded before that, skips the same finding
    """
    path = tmp_path / "insights_posted.json"
    first, second = InsightRegistry(state_path=path), InsightRegistry(state_path=path)
    finding = _make_finding()

    first.record_posted(finding, "https://example.com/1")

    assert second.check_local(finding) == "skip"


def test_a_later_save_keeps_a_post_another_session_recorded(tmp_path):
    """A stale copy written back must not erase another session's record.

    GIVEN two registries loaded from the same file
    WHEN the first records a post and the second then saves its snapshot
    THEN a fresh registry still knows the post
    """
    path = tmp_path / "insights_posted.json"
    first, second = InsightRegistry(state_path=path), InsightRegistry(state_path=path)
    finding = _make_finding()

    first.record_posted(finding, "https://example.com/1")
    second.save_snapshot({"abstract:skill-auditor": {"total": 3}})

    fresh = InsightRegistry(state_path=path)
    assert fresh.check_local(finding) == "skip"
    assert fresh.load_snapshot() == {"abstract:skill-auditor": {"total": 3}}


def test_a_write_that_fails_midway_leaves_the_registry_readable(tmp_path, monkeypatch):
    """A half-written file would read as empty and repost everything.

    GIVEN a registry holding one post
    WHEN the next write dies after writing part of its bytes
    THEN the file still parses and still holds the first post
    """
    path = tmp_path / "insights_posted.json"
    registry = InsightRegistry(state_path=path)
    kept = _make_finding()
    registry.record_posted(kept, "https://example.com/1")

    def partial_write(self, text, *args, **kwargs):
        with open(self, "w", encoding="utf-8") as handle:
            handle.write(text[: len(text) // 2])
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", partial_write)
    with pytest.raises(OSError):
        registry.record_posted(_make_finding(skill="b:other"), "https://example.com/2")
    monkeypatch.undo()

    assert InsightRegistry(state_path=path).check_local(kept) == "skip"


def test_two_sessions_recording_posts_keep_both(tmp_path):
    """GIVEN two registries loaded from one file
    WHEN each records a different post
    THEN a fresh registry knows both
    """
    path = tmp_path / "insights_posted.json"
    first, second = InsightRegistry(state_path=path), InsightRegistry(state_path=path)
    one, other = _make_finding(), _make_finding(skill="b:other")

    first.record_posted(one, "https://example.com/1")
    second.record_posted(other, "https://example.com/2")

    fresh = InsightRegistry(state_path=path)
    assert fresh.check_local(one) == "skip"
    assert fresh.check_local(other) == "skip"
