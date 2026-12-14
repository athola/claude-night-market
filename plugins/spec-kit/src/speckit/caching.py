"""Provide caching utilities for spec-kit performance optimization."""

from __future__ import annotations

import copy
import hashlib
import inspect
import json
import logging
import time
import warnings
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import Any, TypeVar

from speckit._vendored_leyline_atomic_file import write_atomic

F = TypeVar("F", bound=Callable[..., Any])


logger = logging.getLogger(__name__)

# Distinguishes a cache miss from a cached None.
_MISSING: Any = object()


# Separator between category and digest in cache filenames. The digest is
# fixed-width hex, so ``spec__<hex>`` cannot match category ``spec_extra``.
_CATEGORY_SEP = "__"
_DIGEST_GLOB = "[0-9a-f]" * 16


class SpecKitCache:
    """Implement a caching system for spec-kit operations."""

    def __init__(self, cache_dir: Path | None = None) -> None:
        """Initialize cache with optional custom directory."""
        self.cache_dir = cache_dir or Path.home() / ".spec-kit" / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

        # Memory cache for frequently accessed data
        self._memory_cache: dict[str, Any] = {}
        self._cache_timestamps: dict[str, float] = {}

        # Default TTL: 1 hour
        self.default_ttl = 3600

    def _get_cache_key(self, key: str, data: Any | None = None) -> str:
        """Generate a unique cache key."""
        if data is not None:
            # Include data hash in key for data-specific caching. An empty
            # string, 0 or [] is still data and must not share an entry
            # with "no data".
            # SHA256 for collision resistance (not for cryptographic security).
            data_hash = hashlib.sha256(str(data).encode()).hexdigest()[:16]
            return f"{key}_{data_hash}"
        return key

    def _get_cache_path(self, key: str) -> Path:
        """Get file path for cached data.

        The category (the part before the first ``:``) survives into the
        filename so ``invalidate_prefix`` can glob it; the rest is hashed,
        because mapping every non-alphanumeric character to ``_`` made
        ``spec_parsing:plan`` and ``spec.parsing_plan`` the same file.
        """
        category = key.split(":", 1)[0]
        safe_category = "".join(c if c.isalnum() else "_" for c in category)
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        return self.cache_dir / f"{safe_category}{_CATEGORY_SEP}{digest}.json"

    def is_expired(self, key: str, ttl: int | None = None) -> bool:
        """Check if cached data is expired."""
        if ttl is None:
            ttl = self.default_ttl

        if key in self._cache_timestamps:
            return time.time() - self._cache_timestamps[key] > ttl

        # Check file-based cache
        cache_path = self._get_cache_path(key)
        if cache_path.exists():
            file_age = time.time() - cache_path.stat().st_mtime
            return file_age > ttl

        return True  # Not cached = expired

    def get(
        self,
        key: str,
        data: Any | None = None,
        ttl: int | None = None,
        default: Any = None,
    ) -> Any | None:
        """Get cached data, or ``default`` on a miss."""
        cache_key = self._get_cache_key(key, data)

        # Check memory cache first
        if cache_key in self._memory_cache:
            if not self.is_expired(cache_key, ttl):
                # A copy: a caller mutating its result must not change
                # every later hit (the disk copy would disagree).
                return copy.deepcopy(self._memory_cache[cache_key])
            # Remove expired entry
            del self._memory_cache[cache_key]
            if cache_key in self._cache_timestamps:
                del self._cache_timestamps[cache_key]

        # Check file-based cache
        cache_path = self._get_cache_path(cache_key)
        if cache_path.exists() and not self.is_expired(cache_key, ttl):
            try:
                with open(cache_path, encoding="utf-8") as f:
                    cached_data = json.load(f)
                    # Load into memory cache for faster access. The entry
                    # keeps the age it was written with, or every file hit
                    # would restart its TTL.
                    self._memory_cache[cache_key] = cached_data
                    self._cache_timestamps[cache_key] = cache_path.stat().st_mtime
                    return copy.deepcopy(cached_data)
            # ValueError covers JSONDecodeError and UnicodeDecodeError.
            except (OSError, ValueError):
                # Invalid cache file, remove it
                cache_path.unlink(missing_ok=True)

        return default

    def set(
        self,
        key: str,
        value: Any,
        data: Any | None = None,
        ttl: int | None = None,
    ) -> None:
        """Cache a value; expiry is decided by the ``ttl`` given to ``get``.

        ``ttl`` is deprecated and ignored here.
        """
        if ttl is not None:
            warnings.warn(
                "SpecKitCache.set(ttl=...) has no effect; pass ttl to get().",
                DeprecationWarning,
                stacklevel=2,
            )
        cache_key = self._get_cache_key(key, data)

        # Store in memory cache
        self._memory_cache[cache_key] = copy.deepcopy(value)
        self._cache_timestamps[cache_key] = time.time()

        # Store in file-based cache
        cache_path = self._get_cache_path(cache_key)
        try:
            write_atomic(cache_path, json.dumps(value, ensure_ascii=False, indent=2))
        except (OSError, TypeError, ValueError):
            # The comment promised a log and the body dropped the error, so
            # a read-only cache directory meant the file cache silently
            # never populated and set() returned None either way. The
            # in-memory cache above did succeed, so this stays non-fatal;
            # what changes is that the failure is now visible.
            logger.warning(
                "Could not write cache file %s; this run keeps the value in "
                "memory only.",
                cache_path,
                exc_info=True,
            )

    def invalidate(self, key: str | None = None, data: Any = None) -> None:
        """Invalidate cache entries."""
        if key:
            cache_key = self._get_cache_key(key, data)

            # Remove from memory cache
            self._memory_cache.pop(cache_key, None)
            self._cache_timestamps.pop(cache_key, None)

            # Remove file-based cache
            cache_path = self._get_cache_path(cache_key)
            cache_path.unlink(missing_ok=True)
        else:
            # Clear all caches
            self._memory_cache.clear()
            self._cache_timestamps.clear()

            # Remove all cache files
            for cache_file in self.cache_dir.glob("*.json"):
                cache_file.unlink(missing_ok=True)

    def invalidate_prefix(self, prefix: str) -> None:
        """Invalidate all cache entries whose key starts with prefix."""
        stale_keys = [k for k in self._memory_cache if k.startswith(prefix)]
        for k in stale_keys:
            del self._memory_cache[k]
            self._cache_timestamps.pop(k, None)

        # On disk only the category component of a key is readable, so a
        # prefix is matched by its category. A finer prefix clears the
        # whole category's files and leaves the memory cache exact. A
        # prefix with no ":" may end mid-category ("spec" for "specs:x"),
        # so it globs open-ended rather than requiring the "_" separator.
        if ":" in prefix:
            category = prefix.split(":", 1)[0]
            safe_category = "".join(c if c.isalnum() else "_" for c in category)
            pattern = f"{safe_category}{_CATEGORY_SEP}{_DIGEST_GLOB}.json"
        else:
            safe_prefix = "".join(c if c.isalnum() else "_" for c in prefix)
            pattern = f"{safe_prefix}*.json"
        for cache_file in self.cache_dir.glob(pattern):
            cache_file.unlink(missing_ok=True)

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics."""
        cache_files = list(self.cache_dir.glob("*.json"))
        total_size = sum(f.stat().st_size for f in cache_files)

        return {
            "memory_cache_size": len(self._memory_cache),
            "file_cache_count": len(cache_files),
            "file_cache_size_bytes": total_size,
            "file_cache_size_mb": round(total_size / 1024 / 1024, 2),
            "cache_directory": str(self.cache_dir),
        }


# Global cache instance
_cache_instance: SpecKitCache | None = None


def get_cache() -> SpecKitCache:
    """Get or create global cache instance."""
    global _cache_instance
    if _cache_instance is None:
        _cache_instance = SpecKitCache()
    return _cache_instance


def cached(
    ttl: int | None = None,
    key: str | None = None,
    data_arg: str | None = None,
    key_prefix: str | None = None,
) -> Callable[[F], F]:
    """Cache function results with TTL.

    Args:
        ttl: Time to live in seconds
        key: Custom cache key (defaults to function name)
        data_arg: Argument name to include in cache key. When omitted,
            every positional and keyword argument is part of the key,
            through its repr. An argument whose repr carries its id, such
            as a method's ``self``, keys differently in every process, so
            name a stable argument here for those.
            Results round-trip through JSON on disk, so a tuple comes
            back as a list after a restart.
        key_prefix: Prefix applied to the key after the default is
            resolved, so a category reaches entries keyed by function name

    """

    def decorator(func: F) -> F:
        @wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            cache = get_cache()

            # Generate cache key
            cache_key = key or f"{func.__module__}.{func.__name__}"
            if key_prefix:
                cache_key = f"{key_prefix}:{cache_key}"

            # Include specific argument in key if specified. Without one, the
            # whole call is the key: keying on the function name alone
            # returned the first call's result for every later argument.
            # A call with no arguments keeps the bare key, which is what a
            # caller reading the entry back by key alone expects.
            cache_data: Any = None
            if not data_arg:
                if args or kwargs:
                    cache_data = repr((args, sorted(kwargs.items())))
            elif data_arg in kwargs:
                cache_data = kwargs[data_arg]
            else:
                # Read the positional index from the signature, which follows
                # ``__wrapped__``. The code object of a wrapped function only
                # has ``*args`` and ``**kwargs``, so the name was never found.
                params = list(inspect.signature(func).parameters)
                if data_arg in params:
                    arg_index = params.index(data_arg)
                    if arg_index < len(args):
                        cache_data = args[arg_index]

            # Try to get from cache
            cached_result = cache.get(cache_key, cache_data, ttl, default=_MISSING)
            if cached_result is not _MISSING:
                return cached_result

            # Execute function and cache result
            result = func(*args, **kwargs)
            cache.set(cache_key, result, cache_data)

            return result

        return wrapper

    return decorator


class CacheManager:
    """Manage caches for spec-kit operations at a high level."""

    CACHE_CATEGORIES = {
        "spec_parsing": 1800,  # 30 minutes
        "plan_generation": 3600,  # 1 hour
        "task_analysis": 1800,  # 30 minutes
        "artifact_validation": 900,  # 15 minutes
        "dependency_analysis": 3600,  # 1 hour
        "template_rendering": 7200,  # 2 hours
    }

    @classmethod
    def _require_category(cls, category: str) -> None:
        if category not in cls.CACHE_CATEGORIES:
            raise ValueError(
                f"Unknown cache category {category!r}; "
                f"expected one of {sorted(cls.CACHE_CATEGORIES)}"
            )

    @classmethod
    def cache_result(cls, category: str, key: str | None = None) -> Callable[[F], F]:
        """Create a decorator with category-based TTL and category-prefixed key."""
        cls._require_category(category)
        ttl = cls.CACHE_CATEGORIES[category]
        return cached(ttl=ttl, key=key, key_prefix=category)

    @classmethod
    def invalidate_category(cls, category: str) -> None:
        """Invalidate all cache entries for a category."""
        cls._require_category(category)
        get_cache().invalidate_prefix(f"{category}:")
