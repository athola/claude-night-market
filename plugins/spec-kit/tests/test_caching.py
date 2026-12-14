"""Tests for speckit.caching module.

Exercises SpecKitCache, CacheManager, the @cached decorator,
and the get_cache singleton with full coverage of public APIs,
edge cases, and error paths.
"""

from __future__ import annotations

import functools
import json
import logging
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

import speckit
import speckit.caching
from speckit.caching import (
    CacheManager,
    SpecKitCache,
    cached,
    get_cache,
)

# ============================================================================
# SpecKitCache.__init__
# ============================================================================


class TestSpecKitCacheInit:
    """Tests for SpecKitCache constructor."""

    def test_default_cache_dir_is_home_based(self, tmp_path: Path) -> None:
        """Should default to ~/.spec-kit/cache when no dir supplied."""
        with patch.object(Path, "home", return_value=tmp_path):
            cache = SpecKitCache()
        assert cache.cache_dir == tmp_path / ".spec-kit" / "cache"

    def test_custom_cache_dir(self, tmp_path: Path) -> None:
        """Should use provided directory and create it."""
        custom = tmp_path / "my-cache"
        cache = SpecKitCache(cache_dir=custom)
        assert cache.cache_dir == custom
        assert custom.is_dir()

    def test_creates_cache_dir_with_parents(self, tmp_path: Path) -> None:
        """Should create nested directories that do not exist."""
        nested = tmp_path / "a" / "b" / "c"
        cache = SpecKitCache(cache_dir=nested)
        assert nested.is_dir()
        assert cache.cache_dir == nested

    def test_initial_state(self, tmp_path: Path) -> None:
        """Should start with empty memory and timestamps caches."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        assert cache._memory_cache == {}
        assert cache._cache_timestamps == {}
        assert cache.default_ttl == 3600


# ============================================================================
# SpecKitCache._get_cache_key
# ============================================================================


class TestGetCacheKey:
    """Tests for cache key generation."""

    def test_key_without_data(self, tmp_path: Path) -> None:
        """Should return the key verbatim when no data provided."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        assert cache._get_cache_key("my_key") == "my_key"

    def test_key_with_none_data(self, tmp_path: Path) -> None:
        """Should return plain key when data is None."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        assert cache._get_cache_key("k", None) == "k"

    def test_key_with_data_appends_hash(self, tmp_path: Path) -> None:
        """Should append an 8-char SHA256 prefix when data is provided."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        result = cache._get_cache_key("k", "some data")
        assert result.startswith("k_")
        # Hash portion should be 8 hex chars
        hash_part = result.split("_", 1)[1]
        assert len(hash_part) == 16  # same width as the file-path digest
        assert all(c in "0123456789abcdef" for c in hash_part)

    def test_same_data_produces_same_key(self, tmp_path: Path) -> None:
        """Should be deterministic for identical inputs."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        k1 = cache._get_cache_key("k", {"a": 1})
        k2 = cache._get_cache_key("k", {"a": 1})
        assert k1 == k2

    def test_different_data_produces_different_key(self, tmp_path: Path) -> None:
        """Should produce different keys for different data."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        k1 = cache._get_cache_key("k", "alpha")
        k2 = cache._get_cache_key("k", "beta")
        assert k1 != k2

    def test_falsy_data_is_still_data(self, tmp_path: Path) -> None:
        """ "", 0 and [] are inputs; only None means "no data"."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        keys = {cache._get_cache_key("k", d) for d in ("", 0, [])}
        assert "k" not in keys
        assert len(keys) == 3
        assert cache._get_cache_key("k", None) == "k"


# ============================================================================
# SpecKitCache._get_cache_path
# ============================================================================


class TestGetCachePath:
    """Tests for file path generation from cache keys."""

    def test_simple_key(self, tmp_path: Path) -> None:
        """Should produce a .json file in cache_dir carrying the key's category."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        path = cache._get_cache_path("hello")
        assert path.parent == cache.cache_dir
        assert path.name.startswith("hello_") and path.suffix == ".json"

    def test_keys_differing_only_in_punctuation_get_distinct_paths(
        self, tmp_path: Path
    ) -> None:
        """spec_parsing:plan and spec.parsing_plan used to share one file."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        assert cache._get_cache_path("spec_parsing:plan") != cache._get_cache_path(
            "spec.parsing_plan"
        )
        cache.set("spec_parsing:plan", "VALUE_A")
        assert cache.get("spec.parsing_plan") is None

    def test_empty_key(self, tmp_path: Path) -> None:
        """Should handle an empty key without error."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        path = cache._get_cache_path("")
        assert path.parent == cache.cache_dir and path.suffix == ".json"


# ============================================================================
# SpecKitCache.is_expired
# ============================================================================


class TestIsExpired:
    """Tests for cache expiry checking."""

    def test_in_memory_not_expired(self, tmp_path: Path) -> None:
        """Should return False when timestamp is within TTL."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache._cache_timestamps["k"] = time.time()
        assert cache.is_expired("k") is False

    def test_in_memory_expired(self, tmp_path: Path) -> None:
        """Should return True when timestamp exceeds TTL."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache._cache_timestamps["k"] = time.time() - 7200
        assert cache.is_expired("k") is True

    def test_custom_ttl(self, tmp_path: Path) -> None:
        """Should use provided TTL instead of default."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache._cache_timestamps["k"] = time.time() - 5
        assert cache.is_expired("k", ttl=10) is False
        assert cache.is_expired("k", ttl=1) is True

    def test_file_based_not_expired(self, tmp_path: Path) -> None:
        """Should check file mtime when no memory timestamp exists."""
        cache_dir = tmp_path / "cache"
        cache = SpecKitCache(cache_dir=cache_dir)
        cache_path = cache._get_cache_path("k")
        cache_path.write_text("{}")
        assert cache.is_expired("k") is False

    def test_file_based_expired(self, tmp_path: Path) -> None:
        """Should detect expired file by checking mtime against TTL."""
        cache_dir = tmp_path / "cache"
        cache = SpecKitCache(cache_dir=cache_dir)
        cache_path = cache._get_cache_path("k")
        cache_path.write_text("{}")
        # Force old mtime
        old_time = time.time() - 7200
        os.utime(cache_path, (old_time, old_time))
        assert cache.is_expired("k") is True

    def test_zero_ttl_means_always_expired(self, tmp_path: Path) -> None:
        """ttl=0 expires a fresh entry instead of falling back to 3600s.

        ``ttl or default`` read 0 as unset.
        """
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache._cache_timestamps["k"] = time.time() - 0.001
        assert cache.is_expired("k", ttl=0) is True

    def test_file_hit_keeps_the_age_it_was_written_with(self, tmp_path: Path) -> None:
        """A file entry promoted to memory expires on the file's clock.

        Promotion stamped time.time(), so an
        entry 3500s into a 3600s TTL was served again 3000s later.
        """
        writer = SpecKitCache(cache_dir=tmp_path / "cache")
        writer.set("k", {"v": 1})
        written = time.time() - 3500
        os.utime(writer._get_cache_path("k"), (written, written))

        reader = SpecKitCache(cache_dir=tmp_path / "cache")
        assert reader.get("k") == {"v": 1}
        with patch.object(speckit.caching.time, "time", return_value=written + 3700):
            assert reader.get("k") is None

    def test_nonexistent_key_is_expired(self, tmp_path: Path) -> None:
        """Should return True when key is not cached anywhere."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        assert cache.is_expired("nonexistent") is True


# ============================================================================
# SpecKitCache.set and get (round-trip)
# ============================================================================


class TestSetAndGet:
    """Tests for storing and retrieving cached values."""

    def test_set_and_get_basic(self, tmp_path: Path) -> None:
        """Should round-trip a simple value through memory cache."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("key1", {"hello": "world"})
        result = cache.get("key1")
        assert result == {"hello": "world"}

    def test_set_stores_in_memory(self, tmp_path: Path) -> None:
        """Should populate both memory cache and timestamps."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("mk", [1, 2, 3])
        assert "mk" in cache._memory_cache
        assert cache._memory_cache["mk"] == [1, 2, 3]
        assert "mk" in cache._cache_timestamps

    def test_set_stores_on_disk(self, tmp_path: Path) -> None:
        """Should write a JSON file to the cache directory."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("dk", {"disk": True})
        cache_path = cache._get_cache_path("dk")
        assert cache_path.exists()
        with open(cache_path) as f:
            assert json.load(f) == {"disk": True}

    def test_set_with_data_uses_data_key(self, tmp_path: Path) -> None:
        """Should include data hash in cache key when data is provided."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("key", "val1", data="ctx1")
        cache.set("key", "val2", data="ctx2")
        assert cache.get("key", data="ctx1") == "val1"
        assert cache.get("key", data="ctx2") == "val2"

    def test_get_returns_none_for_missing_key(self, tmp_path: Path) -> None:
        """Should return None when key does not exist."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        assert cache.get("missing") is None

    def test_get_expired_memory_entry_returns_none(self, tmp_path: Path) -> None:
        """Should return None and clean up expired memory entries."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("ek", "old_value")
        # Force expiry
        cache._cache_timestamps["ek"] = time.time() - 7200
        # Remove disk file so no fallback either
        cache._get_cache_path("ek").unlink(missing_ok=True)
        result = cache.get("ek")
        assert result is None
        assert "ek" not in cache._memory_cache
        assert "ek" not in cache._cache_timestamps

    def test_get_falls_through_to_disk(self, tmp_path: Path) -> None:
        """Should load from disk when both memory and LRU miss."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        # Write file directly
        cache_path = cache._get_cache_path("disk_only")
        cache_path.write_text(json.dumps({"from": "disk"}))
        result = cache.get("disk_only")
        assert result == {"from": "disk"}
        # Should now be loaded into memory cache
        assert "disk_only" in cache._memory_cache

    def test_get_handles_corrupt_disk_file(self, tmp_path: Path) -> None:
        """Should return None and delete corrupt cache files."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache_path = cache._get_cache_path("corrupt")
        cache_path.write_text("NOT VALID JSON {{{")
        result = cache.get("corrupt")
        assert result is None
        assert not cache_path.exists()

    def test_set_handles_unserializable_value(self, tmp_path: Path) -> None:
        """Should still store in memory even if disk write fails."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        # A set with a custom object that json.dump cannot serialize
        object()
        # This should not raise -- the OSError/TypeError in file write is caught
        # Actually, json.dump raises TypeError not OSError for unserializable
        # But the broad except in the code only catches OSError
        # So we test via making the path unwritable instead
        cache_path = cache._get_cache_path("nowrite")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.mkdir()  # make it a directory so write fails
        cache.set("nowrite", "value")
        # Should still be in memory
        assert cache._memory_cache["nowrite"] == "value"

    def test_get_with_custom_ttl(self, tmp_path: Path) -> None:
        """Should respect per-call TTL override."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("ttl_key", "val")
        # Set timestamp to 5 seconds ago
        cache._cache_timestamps["ttl_key"] = time.time() - 5
        # With TTL of 10, should be valid
        assert cache.get("ttl_key", ttl=10) == "val"
        # With TTL of 2, should be expired
        cache._get_cache_path("ttl_key").unlink(missing_ok=True)
        assert cache.get("ttl_key", ttl=2) is None

    def test_set_writes_file_when_a_directory_holds_the_old_fixed_temp_path(
        self, tmp_path: Path
    ) -> None:
        """A fixed <name>.tmp sibling let any leftover at that path break set()."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache._get_cache_path("k").with_suffix(".tmp").mkdir()

        cache.set("k", {"v": 1})

        assert SpecKitCache(cache_dir=tmp_path / "cache").get("k") == {"v": 1}


# ============================================================================
# SpecKitCache.invalidate
# ============================================================================


class TestInvalidate:
    """Tests for cache invalidation."""

    def test_invalidate_specific_key(self, tmp_path: Path) -> None:
        """Should remove a specific key from all cache layers."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("a", "va")
        cache.set("b", "vb")
        cache.invalidate("a")
        assert cache.get("a") is None
        assert cache.get("b") == "vb"

    def test_invalidate_removes_disk_file(self, tmp_path: Path) -> None:
        """Should delete the JSON file on disk."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("disk_rm", "val")
        cache_path = cache._get_cache_path("disk_rm")
        assert cache_path.exists()
        cache.invalidate("disk_rm")
        assert not cache_path.exists()

    def test_invalidate_all(self, tmp_path: Path) -> None:
        """Should clear all caches and remove all files when key is None."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("x", 1)
        cache.set("y", 2)
        cache.set("z", 3)
        cache.invalidate()
        assert cache._memory_cache == {}
        assert cache._cache_timestamps == {}
        assert list(cache.cache_dir.glob("*.json")) == []

    def test_invalidate_nonexistent_key_leaves_other_entries_intact(
        self, tmp_path: Path
    ) -> None:
        """
        GIVEN a cache holding two live entries
        WHEN invalidate() is called with a key that was never set
        THEN both entries survive in memory and on disk

        "Did not raise" is also true of an invalidate that fell through
        to the clear-all branch, which is the failure worth pinning: the
        key argument is what separates a targeted drop from a flush.
        """
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("kept_a", 1)
        cache.set("kept_b", 2)

        cache.invalidate("does_not_exist")

        assert cache.get("kept_a") == 1
        assert cache.get("kept_b") == 2
        assert len(list(cache.cache_dir.glob("*.json"))) == 2

    @pytest.mark.parametrize(
        ("key", "prefix"),
        [("spec_parsing:plan", "spec_pars"), ("specs:x", "spec")],
    )
    def test_invalidate_prefix_shorter_than_category_drops_disk_entry(
        self, tmp_path: Path, key: str, prefix: str
    ) -> None:
        """
        GIVEN an entry whose category extends past the prefix
        WHEN invalidate_prefix() is called with that shorter prefix
        THEN get() misses instead of reloading the stale file from disk
        """
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set(key, "OLD")

        cache.invalidate_prefix(prefix)

        assert cache.get(key) is None


# ============================================================================
# SpecKitCache.get_cache_stats
# ============================================================================


class TestGetCacheStats:
    """Tests for cache statistics reporting."""

    def test_empty_cache_stats(self, tmp_path: Path) -> None:
        """Should return zeroed stats for an empty cache."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        stats = cache.get_cache_stats()
        assert stats["memory_cache_size"] == 0
        assert stats["file_cache_count"] == 0
        assert stats["file_cache_size_bytes"] == 0
        assert stats["file_cache_size_mb"] == 0.0
        assert stats["cache_directory"] == str(tmp_path / "cache")

    def test_populated_cache_stats(self, tmp_path: Path) -> None:
        """Should accurately report counts and sizes after storing values."""
        cache = SpecKitCache(cache_dir=tmp_path / "cache")
        cache.set("a", {"data": "alpha"})
        cache.set("b", {"data": "bravo"})
        stats = cache.get_cache_stats()
        assert stats["memory_cache_size"] == 2
        assert stats["file_cache_count"] == 2
        assert stats["file_cache_size_bytes"] > 0
        assert isinstance(stats["file_cache_size_mb"], float)


# ============================================================================
# get_cache singleton
# ============================================================================


class TestGetCache:
    """Tests for the global cache singleton accessor."""

    def test_returns_speckit_cache_instance(self, tmp_path: Path) -> None:
        """Should return a SpecKitCache instance."""
        original = speckit.caching._cache_instance
        try:
            speckit.caching._cache_instance = None
            with patch.object(Path, "home", return_value=tmp_path):
                result = get_cache()
            assert isinstance(result, SpecKitCache)
        finally:
            speckit.caching._cache_instance = original

    def test_returns_same_instance_on_repeated_calls(self, tmp_path: Path) -> None:
        """Should return the same object on subsequent calls (singleton)."""
        original = speckit.caching._cache_instance
        try:
            speckit.caching._cache_instance = None
            with patch.object(Path, "home", return_value=tmp_path):
                first = get_cache()
                second = get_cache()
            assert first is second
        finally:
            speckit.caching._cache_instance = original


# ============================================================================
# @cached decorator
# ============================================================================


class TestCachedDecorator:
    """Tests for the @cached function decorator."""

    def test_caches_function_result(self, tmp_path: Path) -> None:
        """Should return cached result on second call."""
        original = speckit.caching._cache_instance
        try:
            speckit.caching._cache_instance = SpecKitCache(cache_dir=tmp_path / "cache")
            call_count = 0

            @cached(ttl=300)
            def compute(x: int) -> int:
                nonlocal call_count
                call_count += 1
                return x * 2

            r1 = compute(5)
            r2 = compute(5)
            assert r1 == 10
            assert r2 == 10
            # Function called only once; second call served from cache
            assert call_count == 1
        finally:
            speckit.caching._cache_instance = original

    def test_custom_key(self, tmp_path: Path) -> None:
        """Should use provided key instead of auto-generated one."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache

            @cached(key="my.custom.key")
            def func() -> str:
                return "result"

            func()
            assert cache.get("my.custom.key") == "result"
        finally:
            speckit.caching._cache_instance = original

    def test_data_arg_from_kwargs(self, tmp_path: Path) -> None:
        """Should include kwarg value in cache key when data_arg is set."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache
            call_count = 0

            @cached(data_arg="name")
            def greet(name: str) -> str:
                nonlocal call_count
                call_count += 1
                return f"Hello {name}"

            r1 = greet(name="Alice")
            r2 = greet(name="Bob")
            r3 = greet(name="Alice")
            assert r1 == "Hello Alice"
            assert r2 == "Hello Bob"
            assert r3 == "Hello Alice"
            # Alice called once (second call cached), Bob once
            assert call_count == 2
        finally:
            speckit.caching._cache_instance = original

    def test_data_arg_from_positional(self, tmp_path: Path) -> None:
        """Should extract data_arg from positional args when not in kwargs."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache
            call_count = 0

            @cached(data_arg="name")
            def greet(name: str) -> str:
                nonlocal call_count
                call_count += 1
                return f"Hi {name}"

            r1 = greet("Charlie")
            r2 = greet("Charlie")
            assert r1 == "Hi Charlie"
            assert r2 == "Hi Charlie"
            assert call_count == 1
        finally:
            speckit.caching._cache_instance = original

    def test_data_arg_from_positional_through_another_decorator(
        self, tmp_path: Path
    ) -> None:
        """A positional data_arg is found under a functools.wraps decorator.

        The lookup read the inner wrapper's code object, whose only
        parameters are ``*args`` and ``**kwargs``, so the name was never
        found and every call shared one key: the second name got the
        first name's result.
        """
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache

            def passthrough(func: Callable[..., Any]) -> Callable[..., Any]:
                @functools.wraps(func)
                def inner(*args: Any, **kwargs: Any) -> Any:
                    return func(*args, **kwargs)

                return inner

            @cached(data_arg="name")
            @passthrough
            def greet(name: str) -> str:
                return f"Hi {name}"

            assert greet("Ada") == "Hi Ada"
            assert greet("Grace") == "Hi Grace"
        finally:
            speckit.caching._cache_instance = original

    def test_signature_is_read_once_at_decoration(self, tmp_path: Path) -> None:
        """Calls do not rebuild the signature: it cost ~60% of a cache hit."""
        original = speckit.caching._cache_instance
        try:
            speckit.caching._cache_instance = SpecKitCache(cache_dir=tmp_path / "c")

            @cached(data_arg="name")
            def greet(name: str) -> str:
                return f"Hi {name}"

            with patch(
                "speckit.caching.inspect.signature",
                side_effect=AssertionError("signature read on a call"),
            ):
                assert greet("Ada") == "Hi Ada"
                assert greet("Ada") == "Hi Ada"
                assert greet("Grace") == "Hi Grace"
        finally:
            speckit.caching._cache_instance = original

    def test_preserves_function_metadata(self, tmp_path: Path) -> None:
        """Should preserve the wrapped function name and docstring."""
        original = speckit.caching._cache_instance
        try:
            speckit.caching._cache_instance = SpecKitCache(cache_dir=tmp_path / "cache")

            @cached()
            def my_documented_func() -> None:
                """My docstring."""

            assert my_documented_func.__name__ == "my_documented_func"
            assert my_documented_func.__doc__ == "My docstring."
        finally:
            speckit.caching._cache_instance = original

    def test_no_ttl_uses_default(self, tmp_path: Path) -> None:
        """Should use default TTL when none is specified."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache

            @cached()
            def func() -> str:
                return "value"

            func()
            # Value should be cached with default TTL (3600s)
            (
                f"{func.__module__}.{func.__wrapped__.__name__}"
                if hasattr(func, "__wrapped__")
                else None
            )
            # Just verify it returns cached value
            assert func() == "value"
        finally:
            speckit.caching._cache_instance = original

    def test_data_arg_not_found_in_args(self, tmp_path: Path) -> None:
        """Should work without error when data_arg is not in args or kwargs."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache

            @cached(data_arg="nonexistent_param")
            def func(x: int) -> int:
                return x + 1

            # data_arg "nonexistent_param" not in co_varnames or kwargs
            # Should still work, just without data-specific keying
            assert func(10) == 11
        finally:
            speckit.caching._cache_instance = original


# ============================================================================
# CacheManager
# ============================================================================


class TestCacheManager:
    """Tests for the high-level CacheManager."""

    def test_cache_categories_defined(self) -> None:
        """Should define TTLs for all expected categories."""
        expected_categories = {
            "spec_parsing",
            "plan_generation",
            "task_analysis",
            "artifact_validation",
            "dependency_analysis",
            "template_rendering",
        }
        assert set(CacheManager.CACHE_CATEGORIES.keys()) == expected_categories

    @pytest.mark.parametrize(
        "category,expected_ttl",
        [
            ("spec_parsing", 1800),
            ("plan_generation", 3600),
            ("task_analysis", 1800),
            ("artifact_validation", 900),
            ("dependency_analysis", 3600),
            ("template_rendering", 7200),
        ],
    )
    def test_category_ttl_values(self, category: str, expected_ttl: int) -> None:
        """Should map each category to its correct TTL in seconds."""
        assert CacheManager.CACHE_CATEGORIES[category] == expected_ttl

    def test_cache_result_returns_decorator(self, tmp_path: Path) -> None:
        """Should return a callable decorator."""
        original = speckit.caching._cache_instance
        try:
            speckit.caching._cache_instance = SpecKitCache(cache_dir=tmp_path / "cache")
            decorator = CacheManager.cache_result("spec_parsing")
            assert callable(decorator)
        finally:
            speckit.caching._cache_instance = original

    def test_cache_result_uses_category_ttl(self, tmp_path: Path) -> None:
        """Should apply the category-specific TTL to the decorator."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache
            call_count = 0

            @CacheManager.cache_result("artifact_validation")
            def validate() -> str:
                nonlocal call_count
                call_count += 1
                return "valid"

            r1 = validate()
            r2 = validate()
            assert r1 == "valid"
            assert r2 == "valid"
            assert call_count == 1
        finally:
            speckit.caching._cache_instance = original

    def test_cache_result_unknown_category_raises(self) -> None:
        """Should reject unknown categories instead of guessing a TTL."""
        with pytest.raises(ValueError, match="unknown_category"):
            CacheManager.cache_result("unknown_category")

    def test_invalidate_unknown_category_raises(self) -> None:
        """A typo in a category name raises instead of invalidating nothing."""
        with pytest.raises(ValueError, match="spec_parsng"):
            CacheManager.invalidate_category("spec_parsng")

    def test_cache_result_with_custom_key(self, tmp_path: Path) -> None:
        """Should pass custom key through to the decorator."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache

            @CacheManager.cache_result("plan_generation", key="my.plan")
            def plan() -> str:
                return "planned"

            plan()
            assert cache.get("plan_generation:my.plan") == "planned"
        finally:
            speckit.caching._cache_instance = original

    def test_invalidate_category_clears_only_that_category(
        self, tmp_path: Path
    ) -> None:
        """Invalidating spec_parsing removes only spec_parsing entries."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache
            cache.set("spec_parsing:key_a", "spec_value")
            cache.set("task_analysis:key_b", "task_value")
            CacheManager.invalidate_category("spec_parsing")
            assert cache.get("spec_parsing:key_a") is None
            assert cache.get("task_analysis:key_b") == "task_value"
        finally:
            speckit.caching._cache_instance = original

    def test_invalidate_category_reaches_entries_keyed_by_function_name(
        self, tmp_path: Path
    ) -> None:
        """cache_result without a key still puts the entry under its category."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache
            calls: list[int] = []

            @CacheManager.cache_result("spec_parsing")
            def parse() -> str:
                calls.append(1)
                return "parsed"

            parse()
            parse()
            assert len(calls) == 1
            CacheManager.invalidate_category("spec_parsing")
            parse()
            assert len(calls) == 2
        finally:
            speckit.caching._cache_instance = original

    def test_cache_result_embeds_category_in_key(self, tmp_path: Path) -> None:
        """cache_result decorator keys are prefixed with category."""
        original = speckit.caching._cache_instance
        try:
            cache = SpecKitCache(cache_dir=tmp_path / "cache")
            speckit.caching._cache_instance = cache

            @CacheManager.cache_result("spec_parsing", key="my_func")
            def my_func() -> str:
                return "result"

            my_func()
            assert cache.get("spec_parsing:my_func") == "result"
        finally:
            speckit.caching._cache_instance = original


# ============================================================================
# __init__.py exports
# ============================================================================


class TestPackageExports:
    """Tests for the speckit package __init__.py exports."""

    def test_version_defined(self) -> None:
        """Should export a version string."""
        assert isinstance(speckit.__version__, str)
        assert len(speckit.__version__.split(".")) == 3

    def test_all_exports(self) -> None:
        """Should export exactly the expected symbols."""
        assert set(speckit.__all__) == {
            "CacheManager",
            "SpecKitCache",
            "cached",
            "get_cache",
        }

    def test_reexports_are_correct_types(self) -> None:
        """Should re-export the actual classes and functions."""
        assert speckit.SpecKitCache is SpecKitCache
        assert speckit.CacheManager is CacheManager
        assert speckit.cached is cached
        assert speckit.get_cache is get_cache


class TestCacheWriteFailureIsVisible:
    """A cache directory that cannot be written must not fail silently.

    ``except OSError: pass`` sat under a comment promising a log, so
    ``set()`` returned None whether the file was written or not. On a
    read-only cache directory the file cache silently never populated,
    and nothing in the process could tell.
    """

    def test_a_failed_cache_write_is_logged(self, tmp_path, caplog, monkeypatch):
        """The failure reaches the log rather than being dropped."""
        cache = SpecKitCache(cache_dir=tmp_path)

        def refuse(*args, **kwargs):
            raise OSError("read-only file system")

        monkeypatch.setattr(os, "replace", refuse)
        with caplog.at_level(logging.WARNING):
            cache.set("key", {"value": 1})

        assert any(
            "cache file" in record.message.lower() for record in caplog.records
        ), f"nothing was logged; records: {[r.message for r in caplog.records]}"

    def test_a_failed_cache_write_keeps_the_memory_cache(self, tmp_path, monkeypatch):
        """The in-memory value still succeeded, so it stays usable."""
        cache = SpecKitCache(cache_dir=tmp_path)

        def refuse(*args, **kwargs):
            raise OSError("read-only file system")

        monkeypatch.setattr(os, "replace", refuse)
        cache.set("key", {"value": 1})

        assert cache.get("key") == {"value": 1}


def test_cached_result_mutation_does_not_leak_into_next_call(tmp_path) -> None:
    """The memory cache kept the caller's object, so mutating a result
    changed every later hit (SPK-1).
    """
    cache = SpecKitCache(cache_dir=tmp_path)
    cache.set("k", {"items": [1]})
    first = cache.get("k")
    first["items"].append(2)
    assert cache.get("k") == {"items": [1]}


def test_get_treats_non_utf8_cache_file_as_miss_and_removes_it(tmp_path) -> None:
    """UnicodeDecodeError escaped the handler written to unlink a bad file (SPK-2)."""
    cache = SpecKitCache(cache_dir=tmp_path)
    cache.set("k", {"a": 1})
    path = cache._get_cache_path(cache._get_cache_key("k", None))
    cache._memory_cache.clear()
    path.write_bytes(b"\xff\xfe not utf8")
    assert cache.get("k", default="miss") == "miss"
    assert not path.exists()
