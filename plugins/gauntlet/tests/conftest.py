"""Shared fixtures for gauntlet tests."""

from __future__ import annotations

import hashlib
import http.client
import json
import subprocess
import textwrap
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture()
def tmp_gauntlet_dir(tmp_path: Path) -> Path:
    """Create a .gauntlet/ directory with standard subdirectories."""
    gauntlet_dir = tmp_path / ".gauntlet"
    for subdir in ("annotations", "progress", "state"):
        (gauntlet_dir / subdir).mkdir(parents=True)
    return gauntlet_dir


@pytest.fixture()
def sample_knowledge_base(tmp_gauntlet_dir: Path) -> Path:
    """Create a knowledge.json with 3 entries."""
    entries = [
        {
            "id": "ke-001",
            "category": "business_logic",
            "module": "billing",
            "concept": "Pro-rata calculation",
            "detail": (
                "When a subscription upgrades mid-cycle, the charge is "
                "pro-rated based on remaining days in the billing period."
            ),
            "related_files": ["src/billing/proration.py"],
            "difficulty": 2,
            "tags": ["billing", "subscription"],
            "extracted_at": "2026-01-01T00:00:00",
            "source": "code",
            "consumers": ["billing_service"],
        },
        {
            "id": "ke-002",
            "category": "architecture",
            "module": "core",
            "concept": "Event sourcing",
            "detail": (
                "All state changes are persisted as an ordered sequence of "
                "events. The current state is derived by replaying events."
            ),
            "related_files": ["src/core/event_store.py"],
            "difficulty": 3,
            "tags": ["architecture", "events"],
            "extracted_at": "2026-01-01T00:00:00",
            "source": "code",
            "consumers": [],
        },
        {
            "id": "ke-003",
            "category": "data_flow",
            "module": "auth",
            "concept": "Token refresh flow",
            "detail": (
                "Access tokens expire after 15 minutes. Refresh tokens are "
                "used to obtain new access tokens without re-authentication."
            ),
            "related_files": ["src/auth/tokens.py"],
            "difficulty": 2,
            "tags": ["auth", "tokens"],
            "extracted_at": "2026-01-01T00:00:00",
            "source": "code",
            "consumers": ["auth_middleware"],
        },
    ]
    kb_path = tmp_gauntlet_dir / "knowledge.json"
    kb_path.write_text(json.dumps(entries, indent=2))
    return kb_path


@pytest.fixture()
def sample_annotation(tmp_gauntlet_dir: Path) -> Path:
    """Create a YAML annotation file for auth-token-expiry."""
    content = textwrap.dedent(
        """\
        id: ann-auth-token-expiry
        category: business_logic
        module: auth
        concept: Token expiry rationale
        detail: >
          The 15-minute access token expiry was chosen after a security audit
          in Q3 2024. The previous value of 60 minutes was flagged as too long
          for high-value accounts. Refresh tokens have a 30-day expiry and are
          rotated on each use.
        related_files:
          - src/auth/tokens.py
          - src/auth/middleware.py
        tags:
          - auth
          - security
          - tokens
        source: annotation
        """
    )
    ann_path = tmp_gauntlet_dir / "annotations" / "auth-token-expiry.yaml"
    ann_path.write_text(content)
    return ann_path


@pytest.fixture()
def sample_python_file(tmp_path: Path) -> Path:
    """Create a Python file with a calculate_discount function."""
    content = textwrap.dedent(
        """\
        from __future__ import annotations


        def calculate_discount(price: float, customer_tier: str) -> float:
            \"\"\"Calculate the discount for a given price and customer tier.

            Business rules:
            - Gold customers receive a 20% discount on all orders.
            - Silver customers receive a 10% discount on orders over $100.
            - Standard customers receive no discount.
            - Discounts cannot be stacked with promotional codes.

            Args:
                price: The original price before discount.
                customer_tier: One of 'gold', 'silver', or 'standard'.

            Returns:
                The discounted price.
            \"\"\"
            if customer_tier == "gold":
                return price * 0.80
            if customer_tier == "silver" and price > 100:
                return price * 0.90
            return price
        """
    )
    py_path = tmp_path / "discounts.py"
    py_path.write_text(content)
    return py_path


class FakeDaemon:
    """Stand-in for ``http.client.HTTPConnection`` at the sidecar boundary.

    Patching the connection class, not a private helper, keeps the
    scorer's URL building and status checks real. Each connection made
    is recorded in ``requests`` as a dict with method, url, body,
    headers, timeout and whether it was closed.
    """

    def __init__(
        self,
        body: bytes = b"",
        status: int = 200,
        raises: BaseException | None = None,
    ) -> None:
        """Answer every request with *status* and *body*, or raise *raises*."""
        self.body = body
        self.status = status
        self.raises = raises
        self.requests: list[dict[str, Any]] = []

    def connect(
        self, host: str, port: int | None = None, timeout: float | None = None
    ) -> _FakeConnection:
        return _FakeConnection(self, host, port, timeout)


class _FakeConnection:
    def __init__(
        self, daemon: FakeDaemon, host: str, port: int | None, timeout: float | None
    ) -> None:
        self._daemon = daemon
        self._record: dict[str, Any] = {
            "host": host,
            "port": port,
            "timeout": timeout,
            "closed": False,
        }
        daemon.requests.append(self._record)

    def request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._record.update(
            method=method,
            url=f"http://{self._record['host']}:{self._record['port']}{path}",
            body=body,
            headers=dict(headers or {}),
        )
        if self._daemon.raises is not None:
            raise self._daemon.raises

    def getresponse(self) -> MagicMock:
        resp = MagicMock()
        resp.status = self._daemon.status
        resp.read.return_value = self._daemon.body
        return resp

    def close(self) -> None:
        self._record["closed"] = True


@contextmanager
def fake_daemon(
    body: bytes = b"",
    status: int = 200,
    raises: BaseException | None = None,
) -> Iterator[FakeDaemon]:
    """Patch ``http.client.HTTPConnection`` with a :class:`FakeDaemon`.

    Usage::

        with fake_daemon(b'{"status":"ok"}') as daemon:
            ...
        assert daemon.requests[0]["url"] == "http://127.0.0.1:12345/health"
    """
    daemon = FakeDaemon(body, status, raises)
    with patch.object(http.client, "HTTPConnection", daemon.connect):
        yield daemon


def fake_git(
    staged_files: list[str] | None, email: str = "dev@example.com"
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Return a ``subprocess.run`` stand-in answering the hooks' git calls.

    ``staged_files=None`` makes ``git diff --cached`` and ``git ls-files --stage``
    fail the way a broken repository does, with ``CalledProcessError``.
    """

    def run(argv: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        if argv[:3] == ["git", "diff", "--cached"]:
            if staged_files is None:
                raise subprocess.CalledProcessError(128, argv, "", "not a repo")
            return subprocess.CompletedProcess(argv, 0, "\n".join(staged_files), "")
        if argv[:3] == ["git", "ls-files", "--stage"]:
            if staged_files is None:
                raise subprocess.CalledProcessError(128, argv, "", "not a repo")
            # One "mode blob-id stage<TAB>path" line per staged file.
            listing = "".join(
                f"100644 {hashlib.sha256(name.encode()).hexdigest()[:40]} 0\t{name}\n"
                for name in staged_files
            )
            return subprocess.CompletedProcess(argv, 0, listing, "")
        if argv[:3] == ["git", "config", "user.email"]:
            return subprocess.CompletedProcess(argv, 0, email + "\n", "")
        raise AssertionError(f"unexpected git call: {argv}")

    return run
