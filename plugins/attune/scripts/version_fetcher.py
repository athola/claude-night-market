#!/usr/bin/env python3
"""Fetch latest versions for dependencies and GitHub Actions."""

from __future__ import annotations

import http.client
import json
import sys
import urllib.request
from functools import lru_cache
from typing import Any

# Failures that mean "could not get a version": offline, timeout, TLS or
# protocol error, a non-2xx status, or a body missing the expected field.
# JSONDecodeError and UnicodeDecodeError are ValueError subclasses.
_FETCH_ERRORS = (
    OSError,
    http.client.HTTPException,
    ValueError,
    KeyError,
)

# The User-Agent urllib.request sends by default. GitHub's API rejects a
# request that carries none, and setting addheaders replaces the default.
_USER_AGENT = f"Python-urllib/{sys.version_info.major}.{sys.version_info.minor}"


def _get_json(url: str, headers: dict[str, str] | None = None) -> Any:
    """GET an https URL and decode its JSON body.

    The opener has an https handler and no other scheme's, so a URL cannot
    become a file read. ``ProxyHandler`` reads ``HTTPS_PROXY`` and
    ``NO_PROXY``. Redirects are not followed: a 3xx, like a 4xx or 5xx,
    raises ``http.client.HTTPException``.

    Raises:
        OSError: connection failure or timeout
        http.client.HTTPException: protocol error or a non-2xx status
        ValueError: body is not UTF-8 JSON

    """
    opener = urllib.request.OpenerDirector()
    opener.add_handler(urllib.request.ProxyHandler())
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.addheaders = [("User-Agent", _USER_AGENT), *(headers or {}).items()]
    with opener.open(url, timeout=5) as response:
        body = response.read()
        if not 200 <= response.status < 300:
            raise http.client.HTTPException(
                f"HTTP Error {response.status}: {response.reason}"
            )
        return json.loads(body.decode())


@lru_cache(maxsize=128)
def fetch_github_action_version(action: str) -> str | None:
    """Fetch latest version tag for a GitHub Action.

    Args:
        action: GitHub action in format "owner/repo"

    Returns:
        Latest version tag (e.g., "v4") or None if fetch fails

    """
    try:
        data = _get_json(
            f"https://api.github.com/repos/{action}/releases/latest",
            headers={"Accept": "application/vnd.github.v3+json"},
        )
        tag_name = data.get("tag_name", "")

        # Return major version (v4.1.2 -> v4)
        if tag_name.startswith("v"):
            major_version: str = tag_name.split(".")[0]
            return major_version

        return str(tag_name)

    except _FETCH_ERRORS as e:
        print(f"Warning: Could not fetch version for {action}: {e}")
        return None


def get_default_action_versions() -> dict[str, str]:
    """Get default GitHub Action versions.

    Returns:
        Dictionary mapping action names to versions

    """
    return {
        "actions/checkout": "v4",
        "actions/setup-python": "v5",
        "actions/setup-node": "v4",
        "dtolnay/rust-toolchain": "stable",
        "Swatinem/rust-cache": "v2",
        "astral-sh/setup-uv": "v2",
        "codecov/codecov-action": "v4",
    }


def get_latest_action_versions(use_cache: bool = True) -> dict[str, str]:
    """Get latest GitHub Action versions with defaults for missing values.

    Args:
        use_cache: Whether to use cached results

    Returns:
        Dictionary mapping action names to latest versions

    """
    if not use_cache:
        fetch_github_action_version.cache_clear()

    default_versions = get_default_action_versions()
    latest_versions = {}

    for action, default_version in default_versions.items():
        version = fetch_github_action_version(action)
        latest_versions[action] = version or default_version

    return latest_versions


@lru_cache(maxsize=32)
def fetch_pypi_latest_version(package: str) -> str | None:
    """Hit ``pypi.org/pypi/<package>/json`` and pull ``info.version``.

    Cached via ``@lru_cache`` so repeated calls in one process are free.

    Args:
        package: PyPI package name

    Returns:
        Latest version string or None on network/parse failure.

    """
    try:
        data = _get_json(f"https://pypi.org/pypi/{package}/json")
        return str(data["info"]["version"])
    except _FETCH_ERRORS as e:
        print(f"Warning: Could not fetch PyPI version for {package}: {e}")
        return None


@lru_cache(maxsize=32)
def fetch_npm_latest_version(package: str) -> str | None:
    """Fetch latest version from npm registry.

    Args:
        package: npm package name

    Returns:
        Latest version string or None

    """
    try:
        data = _get_json(f"https://registry.npmjs.org/{package}/latest")
        return str(data["version"])
    except _FETCH_ERRORS as e:
        print(f"Warning: Could not fetch npm version for {package}: {e}")
        return None


def get_tool_versions(language: str) -> dict[str, str]:
    """Get latest tool versions for a language.

    Args:
        language: Programming language (python, rust, typescript)

    Returns:
        Dictionary of tool versions

    """
    versions = {}

    if language == "python":
        versions.update(
            {
                "ruff": fetch_pypi_latest_version("ruff") or "0.14.0",
                "mypy": fetch_pypi_latest_version("mypy") or "1.18.0",
                "pytest": fetch_pypi_latest_version("pytest") or "8.3.0",
            }
        )
    elif language == "typescript":
        versions.update(
            {
                "typescript": fetch_npm_latest_version("typescript") or "5.5.0",
                "vite": fetch_npm_latest_version("vite") or "5.3.0",
                "eslint": fetch_npm_latest_version("eslint") or "8.57.0",
            }
        )

    return versions


if __name__ == "__main__":
    # Example usage
    print("Fetching latest GitHub Action versions...")
    actions = get_latest_action_versions()
    for action, version in actions.items():
        print(f"  {action}: {version}")

    print("\nFetching latest Python tool versions...")
    python_versions = get_tool_versions("python")
    for tool, version in python_versions.items():
        print(f"  {tool}: {version}")
