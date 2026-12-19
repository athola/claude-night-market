"""Package-hallucination guard logic (shared, network-free core).

Code-generating LLMs recommend packages that do not exist at a
measured rate of 5.2% (commercial models) to 21.7% (open models)
across 576,000 samples (Spracklen et al. 2024, arXiv 2406.10279), and
58% of hallucinated names recur across reruns, making them stable
slopsquatting targets. This module gives the imbue verification spine
a deterministic, offline-first defense:

1. ``parse_packages`` extracts the package names an install command
   would fetch, stripping versions, flags, local paths, and VCS URLs.
2. ``nearest_known`` flags names within a small edit distance of a
   popular package (the typosquat / slopsquat signal), using only a
   bundled known-popular set, so it needs no network.
3. ``assess_packages`` classifies each package and, only for names not
   in the known-popular set, consults an *injected* registry function.
   The registry call is injected (not imported) so the logic is fully
   testable without touching PyPI, npm, or crates.io.

The registry lookup itself (network) is in the hook wrapper, which
passes it in. When the registry cannot be reached, the package is
reported as ``unverified`` rather than ``nonexistent``. The guard
never blocks on a network failure.
"""

from __future__ import annotations

import re
import shlex
import time
from collections.abc import Callable

__all__ = [
    "KNOWN_POPULAR",
    "assess_packages",
    "nearest_known",
    "normalize_name",
    "parse_packages",
    "typo_distance",
]

# Ecosystem install-command signatures. Each entry maps a regex that
# matches the command head to the ecosystem label used downstream.
# `(?:\S*/)?` admits a path-qualified binary (.venv/bin/pip,
# /usr/bin/python3); without it those installs parsed to nothing.
_BIN = r"(?:\S*/)?"
# pip's global options may precede `install` (`pip -q install x`). The
# ones that take a value are excluded from the bare-flag branch, so each
# option has one parse.
_PIP_VALUE_OPTIONS = (
    r"(?:proxy|log|cache-dir|timeout|retries|python|cert|client-cert"
    r"|exists-action|trusted-host|keyring-provider|use-feature|use-deprecated)"
)
_PIP_GLOBAL_OPTIONS = (
    rf"(?:\s+(?:--{_PIP_VALUE_OPTIONS}(?:=|\s+)\S+"
    rf"|-(?!-{_PIP_VALUE_OPTIONS}[=\s])\S+))*"
)
_INSTALL_HEADS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            rf"^\s*(?:{_BIN}python[0-9.]*\s+-m\s+)?{_BIN}pip[0-9.]*"
            rf"{_PIP_GLOBAL_OPTIONS}\s+install\b"
        ),
        "pypi",
    ),
    (re.compile(rf"^\s*{_BIN}pipx\s+install\b"), "pypi"),
    (re.compile(rf"^\s*{_BIN}uv\s+pip\s+install\b"), "pypi"),
    (re.compile(rf"^\s*{_BIN}uv\s+add\b"), "pypi"),
    (re.compile(rf"^\s*{_BIN}uv\s+tool\s+install\b"), "pypi"),
    (re.compile(rf"^\s*{_BIN}(?:poetry|pdm)\s+add\b"), "pypi"),
    (re.compile(rf"^\s*{_BIN}(?:npm|pnpm)\s+(?:install|i|add)\b"), "npm"),
    (re.compile(rf"^\s*{_BIN}yarn\s+add\b"), "npm"),
    (re.compile(rf"^\s*{_BIN}bun\s+add\b"), "npm"),
    (re.compile(rf"^\s*{_BIN}cargo\s+add\b"), "crates"),
]

# Tokens that are flags, not package names.
_FLAG_RE = re.compile(r"^-")
# Flags that consume the following token as their value, never a registry
# package name: -r req.txt, --target dir, --group docs, -F feature. Each
# ecosystem's installers have their own, so a probe of "build_out" or
# "docs" does not 404 and block a legitimate install.
_COMMON_VALUE_FLAGS = frozenset(
    {"-r", "--requirement", "-c", "--constraint", "-e", "--editable"}
)
_VALUE_FLAGS = {
    "pypi": _COMMON_VALUE_FLAGS
    | {
        "-t",
        "--target",
        "--prefix",
        "--root",
        "--src",
        "-i",
        "--index-url",
        "--extra-index-url",
        "--index",
        "-f",
        "--find-links",
        "--trusted-host",
        "--platform",
        "--python-version",
        "--implementation",
        "--abi",
        "--cache-dir",
        "--log",
        "--proxy",
        "--timeout",
        "--retries",
        "--group",
        "-G",
        "--optional",
        "--extra",
        "-E",
        "--extras",
        "--source",
        "--branch",
        "--tag",
        "--rev",
        "-p",
        "--python",
        "--package",
        "--directory",
        "-C",
        "--config-settings",
    },
    "npm": _COMMON_VALUE_FLAGS
    | {
        "--prefix",
        "--registry",
        "-w",
        "--workspace",
        "--tag",
        "--cache",
        "--omit",
        "--include",
    },
    "crates": _COMMON_VALUE_FLAGS
    | {
        "-F",
        "--features",
        "-p",
        "--package",
        "--rename",
        "--git",
        "--branch",
        "--tag",
        "--rev",
        "--path",
        "--registry",
        "--target",
        "--manifest-path",
    },
}
# Flags that take a value for one installer and are bare switches for
# another in the same ecosystem: `-w` names a workspace for npm but is
# pnpm's --workspace-root, and yarn has no `-w`. `--omit` and `--include`
# take a value only under npm itself; elsewhere the next token is checked.
_NPM_ONLY_VALUE_FLAGS = frozenset({"--omit", "--include"})
_BARE_SWITCHES = {
    "pnpm": frozenset({"-w"}) | _NPM_ONLY_VALUE_FLAGS,
    "yarn": frozenset({"-w"}) | _NPM_ONLY_VALUE_FLAGS,
    "bun": _NPM_ONLY_VALUE_FLAGS,
}
# pypi flags that take a value only under some installers. `uv add
# --no-binary` is a bare switch, so skipping the next token there would
# let `uv add --no-binary evilpkg` through unchecked. Each set is added
# only for the installers that read the flag's value; elsewhere the next
# token is checked, which risks a false positive and never a bypass.
_PIP_ONLY_VALUE_FLAGS = frozenset({"--upgrade-strategy", "--progress-bar", "--report"})
_PIP_AND_UV_PIP_VALUE_FLAGS = frozenset({"--no-binary", "--only-binary"})
_UV_VALUE_FLAGS = frozenset(
    {"--resolution", "--prerelease", "--index-strategy", "--python-platform"}
)
_UV_PIP_HEAD_RE = re.compile(r"(?:^|[\s/])uv\s+pip\s+install\b")
_UV_HEAD_RE = re.compile(r"(?:^|[\s/])uv\s")
_PIP_HEAD_RE = re.compile(r"(?:^|[\s/])pip[0-9.]*\s")


def _installer_value_flags(head: str) -> frozenset[str]:
    """Return the value-taking flags particular to the installer in *head*."""
    if _UV_PIP_HEAD_RE.search(head):
        return _PIP_AND_UV_PIP_VALUE_FLAGS | _UV_VALUE_FLAGS
    if _UV_HEAD_RE.search(head):
        return _UV_VALUE_FLAGS
    if _PIP_HEAD_RE.search(head):
        return _PIP_ONLY_VALUE_FLAGS | _PIP_AND_UV_PIP_VALUE_FLAGS
    return frozenset()


# Where one shell command ends and the next begins. A subshell or command
# substitution opener and closer also start a new command, so the install
# inside "(pip install x)" or "$(pip install x)" heads its own segment.
_SHELL_SEPARATOR_RE = re.compile(r"&&|\|\||\$\(|[;|&\n()`]")
# A descriptor duplication ("2>&1", ">&2") holds an "&" that is not a
# separator. It is removed before the command is split.
_FD_DUP_RE = re.compile(r"\d*[<>]&\d*-?")
# A redirection operator; bare, its target is the next token.
_REDIRECT_RE = re.compile(r"^\d*(?:>>?|<)")
# Words that run the command after them: "sudo pip install x" fetches x.
# Their flags and "NAME=value" assignments are skipped with them, and
# the user, group and directory flags of sudo and env take a value.
# timeout reads a duration first, and nice and xargs have flags that take
# a value of their own.
_COMMAND_PREFIX_RE = re.compile(
    r"^\s*(?:(?:sudo|env|nohup|time|command|exec)\s+(?:-[ugC]\s+\S+\s+|-\S+\s+)*"
    r"|timeout\s+(?:-[sk]\s+\S+\s+|-\S+\s+)*\S+\s+"
    r"|nice\s+(?:-n\s+\S+\s+|-\S+\s+)*"
    r"|xargs\s+(?:-[adEILnPs]\s+\S+\s+|-\S+\s+)*"
    r"|[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+"
)
# Targets that are local paths or VCS/URL references, never a registry name.
_NON_REGISTRY_RE = re.compile(
    r"(^[./~])|(^[a-z]+\+)|(://)|(\.git$)|(^\.$)|(^[^@].*/)|(\.(whl|zip|tar\.gz|tgz)$)"
)

# Curated known-popular packages per ecosystem. Two jobs:
#   - common installs short-circuit before any network call;
#   - they are the reference set for typosquat distance.
# Intentionally modest: the top, most-impersonated names. Extend freely.
KNOWN_POPULAR: dict[str, frozenset[str]] = {
    "pypi": frozenset(
        {
            "requests",
            "numpy",
            "pandas",
            "flask",
            "django",
            "fastapi",
            "pydantic",
            "httpx",
            "aiohttp",
            "pytest",
            "scipy",
            "scapy",
            "scikit-learn",
            "matplotlib",
            "pillow",
            "boto3",
            "sqlalchemy",
            "click",
            "rich",
            "tqdm",
            "pyyaml",
            "setuptools",
            "wheel",
            "torch",
            "tensorflow",
            "transformers",
            "openai",
            "anthropic",
            "beautifulsoup4",
            "lxml",
            "urllib3",
            "certifi",
            "cryptography",
            "redis",
            "celery",
            "uvicorn",
            "starlette",
            "jinja2",
            "werkzeug",
            "ruff",
            "mypy",
            "black",
        }
    ),
    "npm": frozenset(
        {
            "react",
            "react-dom",
            "vue",
            "angular",
            "express",
            "lodash",
            "axios",
            "typescript",
            "vite",
            "webpack",
            "eslint",
            "prettier",
            "jest",
            "vitest",
            "next",
            "tailwindcss",
            "zod",
            "chalk",
            "commander",
            "left-pad",
            "dotenv",
            "moment",
            "uuid",
            "rxjs",
            "redux",
            "svelte",
        }
    ),
    "crates": frozenset(
        {
            "serde",
            "tokio",
            "clap",
            "rand",
            "regex",
            "reqwest",
            "anyhow",
            "thiserror",
            "syn",
            "quote",
            "log",
            "tracing",
            "futures",
            "hyper",
            "serde_json",
            "itertools",
            "chrono",
            "rayon",
            "bytes",
            "async-trait",
        }
    ),
}

# Names within this edit distance of a known-popular package, but not
# themselves known, are treated as typosquat / slopsquat suspects.
_TYPOSQUAT_MAX_DISTANCE = 2


# Below these lengths a name gets no typo distance, then one edit.
_SHORT_NAME = 5
_MEDIUM_NAME = 8


def _allowed_distance(name: str) -> int:
    """Edits a name of this length may be from a popular one and still be a typo.

    Short names crowd together: ``sync`` is one edit from ``syn`` and
    ``numba`` two from ``numpy``, both real. A flat distance of 2 blocked
    them in enforce mode. Under five characters nothing is judged, under
    eight one edit is, and longer names get the full two.
    """
    if len(name) < _SHORT_NAME:
        return 0
    if len(name) < _MEDIUM_NAME:
        return 1
    return _TYPOSQUAT_MAX_DISTANCE


def typo_distance(a: str, b: str) -> int:
    """Levenshtein distance with an adjacent swap counted as one edit.

    A swapped pair (``nmupy``) is the commonest typo and the commonest
    squat, and plain Levenshtein charges it two.
    """
    rows = [list(range(len(b) + 1))]
    for i in range(1, len(a) + 1):
        row = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            row[j] = min(rows[i - 1][j] + 1, row[j - 1] + 1, rows[i - 1][j - 1] + cost)
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                row[j] = min(row[j], rows[i - 2][j - 2] + 1)
        rows.append(row)
    return rows[-1][-1]


_SHELL_WRAPPER_RE = re.compile(
    r"(?:^|(?<=\s))(?:\S*/)?(?:ba|z|da|k)?sh"
    r"(?:\s+[-+]o\s+\w+|\s+-(?![a-zA-Z]*c)[a-zA-Z]+)*\s+-[a-zA-Z]*c[a-zA-Z]*\s+"
    r"""(?:'(?P<single>[^']*)'|"(?P<double>(?:\\.|[^"\\])*)")"""
)


def _shell_script(match: re.Match[str]) -> str:
    """Return the script text the shell runs, escapes in double quotes undone."""
    if match.group("single") is not None:
        return match.group("single")
    return re.sub(r'\\(["\\$`])', r"\1", match.group("double"))


def parse_packages(command: str) -> list[tuple[str, str]]:
    """Return ``(ecosystem, name)`` pairs an install command would fetch.

    Versions (``==``, ``@``, ``>=``...), flags, local paths, and VCS
    URLs are stripped. A non-install command returns an empty list.
    """
    # Each command in a chain ("a && b; c | d") runs, so each is parsed on
    # its own. "pip install x && pytest" reads only x; "pip install x &&
    # pip install y" reads both.
    # A shell wrapper hides the install inside a quoted script; parse the
    # script itself, before the separators inside its quotes are split.
    command = _SHELL_WRAPPER_RE.sub(_shell_script, command)
    packages: list[tuple[str, str]] = []
    for segment in _SHELL_SEPARATOR_RE.split(_FD_DUP_RE.sub(" ", command)):
        text = _COMMAND_PREFIX_RE.sub("", segment).strip()
        packages.extend(_parse_install_segment(text))
    return packages


def _parse_install_segment(text: str) -> list[tuple[str, str]]:
    """Parse one separator-free command. A non-install returns ``[]``."""
    ecosystem = None
    head = None
    for pattern, eco in _INSTALL_HEADS:
        match = pattern.match(text)
        if match:
            ecosystem = eco
            head = match.group(0)
            break
    if ecosystem is None or head is None:
        return []

    packages: list[tuple[str, str]] = []
    skip_next = False
    value_flags = (
        _VALUE_FLAGS[ecosystem] | _installer_value_flags(head)
    ) - _BARE_SWITCHES.get(head.split()[0].rsplit("/", 1)[-1], frozenset())
    # shlex keeps a quoted specifier such as "requests >= 2" in one token.
    # Its comments=True also ends a word at a mid-word "#", as in a
    # "#egg=" fragment, where the shell starts a comment only at a "#"
    # that opens a word. The loop below applies the shell's rule.
    try:
        tokens = shlex.split(text[len(head) :])
    except ValueError:
        tokens = text[len(head) :].split()
    for token in tokens:
        if skip_next:
            skip_next = False
            continue
        if token.startswith("#"):
            break  # the rest of the line is a comment
        redirect = _REDIRECT_RE.match(token)
        if redirect:
            # Bare ("> log") names its file in the next token.
            skip_next = redirect.end() == len(token)
            continue
        if token in value_flags:
            skip_next = True
            continue
        if _FLAG_RE.match(token):
            continue
        unquoted = token.strip("'\"")
        if _NON_REGISTRY_RE.search(unquoted):
            continue
        name = _strip_version(unquoted)
        if name:
            packages.append((ecosystem, name))
    return packages


def _strip_version(token: str) -> str:
    """Strip a version specifier from a package token.

    Handles ``requests==2.31``, ``left-pad@1.3.0``, ``numpy>=1.20``, and
    bare ``serde``. A leading ``@scope/name`` npm token keeps its scope.
    """
    # Preserve npm scoped names: @scope/name (the @ is at position 0).
    if token.startswith("@") and "/" in token:
        scope, _, rest = token.partition("/")
        rest = re.split(r"[@<>=!~^]", rest, maxsplit=1)[0]
        return f"{scope}/{rest}"
    return re.split(r"[@<>=!~^\[]", token, maxsplit=1)[0].strip()


_PEP503_SEPARATORS = re.compile(r"[-_.]+")


def normalize_name(name: str, ecosystem: str) -> str:
    """Return the name a registry compares, so equivalent spellings match.

    PyPI compares names after lowercasing and collapsing runs of ``-``,
    ``_`` and ``.`` to ``-`` (PEP 503): ``scikit_learn`` and
    ``Requests`` are ``scikit-learn`` and ``requests``. Other ecosystems
    are compared as written.
    """
    if ecosystem == "pypi":
        return _PEP503_SEPARATORS.sub("-", name).lower()
    return name


# Established packages one or two edits from a KNOWN_POPULAR name. Check
# each against its registry before adding: PyPI `jinja` (last release
# 2008) and crates.io `future` (a 0.0.0 placeholder) are the typos of
# jinja2 and futures, which is what this guard exists to catch. Edit
# distance alone would deny them, and no registry answer can clear a
# typosquat finding, so they are listed here and pass like popular ones.
KNOWN_NEAR_NEIGHBORS: dict[str, frozenset[str]] = {
    "pypi": frozenset({"torchx"}),
    "npm": frozenset({"preact"}),
}


def nearest_known(name: str, ecosystem: str) -> str | None:
    """Return a popular package this name likely typosquats, else None.

    Returns None when *name* is itself a known-popular package or is too
    distant from every known one to be a plausible typo.
    """
    known = KNOWN_POPULAR.get(ecosystem, frozenset())
    name = normalize_name(name, ecosystem)
    if name in known:
        return None
    allowed = _allowed_distance(name)
    best: str | None = None
    best_distance = allowed + 1
    for candidate in known:
        # A length gap larger than the threshold cannot be within distance.
        if abs(len(candidate) - len(name)) > allowed:
            continue
        distance = typo_distance(name, candidate)
        if distance < best_distance:
            best_distance = distance
            best = candidate
    if best is not None and 1 <= best_distance <= allowed:
        return best
    return None


def assess_packages(
    command: str,
    registry_fn: Callable[[str, str], bool | None] | None = None,
    budget_seconds: float | None = None,
) -> list[dict[str, str]]:
    """Classify each package an install command would fetch.

    ``registry_fn(name, ecosystem)`` returns True (exists), False
    (definitively absent), or None (could not determine / offline). It
    is only called for names that are neither popular nor a typosquat
    suspect. When omitted, no registry check is performed and unknown
    names are left implicit.

    ``budget_seconds`` bounds the total time spent in ``registry_fn``
    across the whole command. Without it a long install list multiplies
    the per-lookup timeout without limit, and a PreToolUse hook killed by
    the harness emits no decision at all, which is the same as no gate:
    the failure lands exactly when a long list makes a hallucinated name
    most likely. Names reached after the budget is spent are reported as
    ``unverified``, which warns and never blocks.

    Returns a list of findings, each a dict with ``name``, ``ecosystem``,
    ``kind`` (``typosquat`` | ``nonexistent`` | ``unverified``), and a
    human-readable ``detail``.
    """
    findings: list[dict[str, str]] = []
    deadline = None if budget_seconds is None else time.monotonic() + budget_seconds
    for ecosystem, name in parse_packages(command):
        known = KNOWN_POPULAR.get(ecosystem, frozenset()) | KNOWN_NEAR_NEIGHBORS.get(
            ecosystem, frozenset()
        )
        if normalize_name(name, ecosystem) in known:
            continue

        # Edit distance alone decides: a typosquat that is registered is
        # the attack, so the registry is consulted only for unknown names.
        suspect = nearest_known(name, ecosystem)
        if suspect is not None:
            detail = (
                f"'{name}' is one or two edits from the popular "
                f"package '{suspect}'. Possible typosquat or "
                f"slopsquat. Confirm the exact name before installing."
            )
            findings.append(_finding(name, ecosystem, "typosquat", detail))
            continue

        if registry_fn is None:
            continue

        if deadline is not None and time.monotonic() >= deadline:
            detail = (
                f"Ran out of the registry-lookup budget before "
                f"reaching '{name}'. Confirm it exists before "
                f"relying on it."
            )
            findings.append(_finding(name, ecosystem, "unverified", detail))
            continue

        finding = _registry_finding(name, ecosystem, registry_fn(name, ecosystem))
        if finding is not None:
            findings.append(finding)
    return findings


def _finding(name: str, ecosystem: str, kind: str, detail: str) -> dict[str, str]:
    """Return one assess_packages finding."""
    return {"name": name, "ecosystem": ecosystem, "kind": kind, "detail": detail}


def _registry_finding(
    name: str, ecosystem: str, exists: bool | None
) -> dict[str, str] | None:
    """Return the finding a registry answer implies, or None when it exists."""
    if exists is False:
        detail = (
            f"'{name}' was not found in the {ecosystem} registry. "
            f"LLM-suggested packages are hallucinated 5-22% of the "
            f"time; verify the name exists before installing."
        )
        return _finding(name, ecosystem, "nonexistent", detail)
    if exists is None:
        detail = (
            f"Could not reach the {ecosystem} registry to verify "
            f"'{name}'. Confirm it exists before relying on it."
        )
        return _finding(name, ecosystem, "unverified", detail)
    return None
