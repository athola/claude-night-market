"""Shared constants for the gauntlet plugin."""

from __future__ import annotations

# The 1-4 difficulty scale shared by knowledge entries, challenges and
# answer records, and the ceiling extraction assigns to long functions.
MIN_DIFFICULTY = 1
MAX_DIFFICULTY = 4

SECURITY_KEYWORDS: frozenset[str] = frozenset(
    {
        "auth",
        "login",
        "password",
        "token",
        "session",
        "crypt",
        "secret",
        "credential",
        "permission",
        "sql",
        "query",
        "execute",
        "sanitize",
        "encrypt",
        "decrypt",
        "hash",
        "sign",
        "verify",
        "admin",
    }
)
