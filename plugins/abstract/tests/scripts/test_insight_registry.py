"""Tests for InsightRegistry content-hash deduplication."""

import io
import json
import sys
import threading
from datetime import datetime, timezone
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

    real_open = io.open

    class _DiesMidway:
        """A write handle that lands half its bytes, then fails."""

        def __init__(self, handle):
            self._handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            self._handle.close()

        def write(self, data):
            self._handle.write(data[: len(data) // 2])
            raise OSError("disk full")

        def __getattr__(self, name):
            return getattr(self._handle, name)

    def open_dies_midway(file, mode="r", *args, **kwargs):
        handle = real_open(file, mode, *args, **kwargs)
        return _DiesMidway(handle) if "w" in mode else handle

    # Every Python file write goes through io.open, whichever helper the
    # registry uses to save, so the failure lands inside the write itself.
    monkeypatch.setattr(io, "open", open_dies_midway)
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


def test_only_one_of_two_overlapping_sessions_claims_a_finding(tmp_path):
    """GIVEN two sessions that both reach the same finding at once
    WHEN each tries to claim it before posting
    THEN exactly one claim succeeds, so one Discussion is opened
    """
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    barrier = threading.Barrier(8)
    won = []

    def session():
        registry = InsightRegistry(state_path=path)
        barrier.wait()
        won.append(registry.claim(finding))

    threads = [threading.Thread(target=session) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert won.count(True) == 1


def test_a_released_claim_can_be_claimed_again(tmp_path):
    """GIVEN a claim whose post then failed
    WHEN it is released
    THEN the next session can claim and post it
    """
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    first = InsightRegistry(state_path=path)
    assert first.claim(finding)

    first.release(finding)

    assert InsightRegistry(state_path=path).claim(finding)


def test_a_claim_left_by_a_crashed_session_expires(tmp_path):
    """GIVEN a claim from a session that never recorded or released it
    WHEN an hour has passed
    THEN another session can claim the finding
    """
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    InsightRegistry(state_path=path).claim(finding)
    state = json.loads(path.read_text())
    for entry in state["posted_hashes"].values():
        entry["claimed_at"] = "2000-01-01T00:00:00+00:00"
    path.write_text(json.dumps(state))

    assert InsightRegistry(state_path=path).claim(finding)


def test_a_corrupt_registry_is_reported(tmp_path, capsys):
    """GIVEN a registry file that does not parse
    WHEN it is read
    THEN a warning names the file, because every finding will post again
    """
    path = tmp_path / "insights_posted.json"
    path.write_text("{not json")

    InsightRegistry(state_path=path).check_local(_make_finding())

    assert str(path) in capsys.readouterr().err


def test_a_snapshot_saved_by_another_session_is_read(tmp_path):
    """GIVEN two registries loaded from the same file
    WHEN the first saves a snapshot
    THEN the second reads that snapshot, not the one it loaded with
    """
    path = tmp_path / "insights_posted.json"
    first, second = InsightRegistry(state_path=path), InsightRegistry(state_path=path)

    first.save_snapshot({"a:b": {"total": 1}})

    assert second.load_snapshot() == {"a:b": {"total": 1}}


def test_the_default_registry_follows_a_relocated_config_dir(tmp_path, monkeypatch):
    """GIVEN CLAUDE_CONFIG_DIR set, as Claude Code relocates its home
    WHEN a registry is built without a path and records a post
    THEN the record lands under that dir, beside posted.json and config.json
    """
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))

    InsightRegistry().record_posted(_make_finding(), "https://example.com/1")

    assert (tmp_path / "skills" / "discussions" / "insights_posted.json").exists()
    assert not (tmp_path / "home" / ".claude").exists()


def test_a_registry_that_is_not_an_object_reads_as_empty(tmp_path, capsys):
    """GIVEN a registry file holding valid JSON that is not an object
    WHEN it is read
    THEN it reads as empty with a warning, instead of raising and turning
    the insight engine off until someone deletes the file
    """
    path = tmp_path / "insights_posted.json"
    path.write_text("[]")

    assert InsightRegistry(state_path=path).check_local(_make_finding()) == "create"
    assert str(path) in capsys.readouterr().err


def test_a_stalled_session_cannot_release_a_claim_it_lost(tmp_path):
    """GIVEN a claim that expired and was taken over by another session
    WHEN the first session's post fails and it releases
    THEN the second session's claim stands, so a third cannot post again
    """
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    stalled = InsightRegistry(state_path=path)
    assert stalled.claim(finding)
    state = json.loads(path.read_text())
    for entry in state["posted_hashes"].values():
        entry["claimed_at"] = "2000-01-01T00:00:00+00:00"
    path.write_text(json.dumps(state))
    assert InsightRegistry(state_path=path).claim(finding)

    stalled.release(finding)

    assert not InsightRegistry(state_path=path).claim(finding)


def test_a_session_that_never_claimed_cannot_release_an_older_claim(tmp_path):
    """A claim written before claim ids has none, and None == None is no proof."""
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    now = datetime.now(timezone.utc).isoformat()
    path.write_text(
        json.dumps(
            {
                "posted_hashes": {
                    finding_hash(finding): {"pending": True, "claimed_at": now}
                }
            }
        )
    )

    InsightRegistry(state_path=path).release(finding)

    assert finding_hash(finding) in json.loads(path.read_text())["posted_hashes"]


@pytest.mark.parametrize(
    "bad",
    [
        {"posted_hashes": []},
        {"posted_hashes": "x"},
        {"posted_hashes": 3},
        {"posted_hashes": {"h": "x"}},
        {"last_snapshot": [1]},
    ],
    ids=["list", "str", "int", "entry-not-object", "snapshot-not-object"],
)
def test_a_registry_with_a_part_of_the_wrong_type_reads_as_empty(tmp_path, bad):
    path = tmp_path / "insights_posted.json"
    path.write_text(json.dumps(bad))
    registry = InsightRegistry(state_path=path)

    assert registry.check_local(_make_finding()) == "create"
    assert registry.load_snapshot() == {}

    assert InsightRegistry(state_path=path).check_local(_make_finding()) == "create"


@pytest.mark.parametrize(
    "entry",
    [
        {"pending": True, "claimed_at": 5},
        {"pending": True, "claimed_at": None},
        {"posted_at": 20260101, "url": "u"},
    ],
    ids=["claimed-int", "claimed-null", "posted-int"],
)
def test_an_entry_with_an_unreadable_time_counts_as_stale(tmp_path, entry):
    """A hand-edited time reads as expired, never as a crash."""
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    path.write_text(json.dumps({"posted_hashes": {finding_hash(finding): entry}}))

    assert InsightRegistry(state_path=path).check_local(finding) == "create"


def test_a_claim_with_a_naive_time_is_read_as_utc(tmp_path):
    path = tmp_path / "insights_posted.json"
    finding = _make_finding()
    naive_now = datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
    path.write_text(
        json.dumps(
            {
                "posted_hashes": {
                    finding_hash(finding): {"pending": True, "claimed_at": naive_now}
                }
            }
        )
    )

    assert not InsightRegistry(state_path=path).claim(finding)
