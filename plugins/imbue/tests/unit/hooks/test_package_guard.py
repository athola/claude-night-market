# ruff: noqa: D101,D102,D103,D205,D212,E501
"""Tests for the package-hallucination guard logic.

Feature: Defend against package hallucination and slopsquatting

As the imbue verification spine
I want to detect installs of nonexistent or typosquatted packages
So that hallucinated dependencies (5.2-21.7% of LLM suggestions,
Spracklen 2024) never reach the environment unverified.

The pure logic is in hooks/shared/package_guard.py so it can be
tested without network access. The registry lookup is injected as a
function, so these tests never touch PyPI/npm/crates.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest


@pytest.fixture
def pg():
    """Import the package_guard shared module via importlib."""
    shared = Path(__file__).resolve().parents[3] / "hooks" / "shared"
    module_path = shared / "package_guard.py"
    spec = importlib.util.spec_from_file_location("package_guard", module_path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["package_guard"] = mod
    spec.loader.exec_module(mod)
    return mod


class TestParsePackages:
    """Feature: extract installed package names from a shell command."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "command,expected",
        [
            ("pip install requests numpy", [("pypi", "requests"), ("pypi", "numpy")]),
            ("pip3 install requests", [("pypi", "requests")]),
            ("python -m pip install flask", [("pypi", "flask")]),
            ("uv pip install httpx", [("pypi", "httpx")]),
            ("uv add pydantic", [("pypi", "pydantic")]),
            ("npm install react", [("npm", "react")]),
            ("npm i lodash", [("npm", "lodash")]),
            ("yarn add typescript", [("npm", "typescript")]),
            ("pnpm add vite", [("npm", "vite")]),
            ("cargo add serde", [("crates", "serde")]),
            ("git status", []),
            ("echo pip install foo", []),
        ],
        ids=[
            "pip-multi",
            "pip3",
            "python-m-pip",
            "uv-pip",
            "uv-add",
            "npm-install",
            "npm-i",
            "yarn-add",
            "pnpm-add",
            "cargo-add",
            "non-install",
            "install-in-string-arg",
        ],
    )
    def test_parse(self, pg, command, expected):
        assert pg.parse_packages(command) == expected

    @pytest.mark.unit
    def test_strips_versions_and_flags(self, pg):
        cmd = "pip install --upgrade requests==2.31.0 -r requirements.txt"
        assert pg.parse_packages(cmd) == [("pypi", "requests")]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("pip install --target build_out requests", [("pypi", "requests")]),
            ("pip install -t libs requests", [("pypi", "requests")]),
            ("pip install -i https://x/simple requests", [("pypi", "requests")]),
            ("npm install --prefix frontend lodash", [("npm", "lodash")]),
            ("npm install -w app lodash", [("npm", "lodash")]),
            ("uv add --group docs sphinx", [("pypi", "sphinx")]),
            ("uv add --optional cli rich", [("pypi", "rich")]),
            ("poetry add -G dev pytest", [("pypi", "pytest")]),
            ("cargo add serde --features derive_more", [("crates", "serde")]),
            ("cargo add tokio -F full", [("crates", "tokio")]),
            ("cargo add serde -p core", [("crates", "serde")]),
            ("pip install --no-binary :all: lxml", [("pypi", "lxml")]),
            ("pip install --only-binary :all: numpy", [("pypi", "numpy")]),
            ("pip install --upgrade-strategy eager requests", [("pypi", "requests")]),
            ("pip install --report report.json requests", [("pypi", "requests")]),
            ("pip install --progress-bar off rich", [("pypi", "rich")]),
            ("pip install -C opt=1 lxml", [("pypi", "lxml")]),
            ("uv add --resolution lowest-direct httpx", [("pypi", "httpx")]),
            ("uv pip install --prerelease allow httpx", [("pypi", "httpx")]),
            ("npm install --omit dev lodash", [("npm", "lodash")]),
            ("python -m pip install --no-binary :all: lxml", [("pypi", "lxml")]),
            ("uv pip install --no-binary lxml lxml", [("pypi", "lxml")]),
        ],
    )
    def test_an_option_value_is_not_a_package(self, pg, command, expected):
        """A flag's value was probed as a package and 404s blocked the install."""
        assert pg.parse_packages(command) == expected

    @pytest.mark.unit
    def test_a_quoted_specifier_with_spaces_is_one_package(self, pg):
        """`"requests >= 2"` split on whitespace made `2` a package."""
        cmd = 'pip install "requests >= 2" urllib3'
        assert pg.parse_packages(cmd) == [("pypi", "requests"), ("pypi", "urllib3")]

    @pytest.mark.unit
    def test_skips_local_and_vcs_targets(self, pg):
        cmd = "pip install -e . git+https://github.com/x/y.git ./local"
        assert pg.parse_packages(cmd) == []

    @pytest.mark.unit
    def test_strips_npm_scope_version(self, pg):
        assert pg.parse_packages("npm install left-pad@1.3.0") == [("npm", "left-pad")]

    @pytest.mark.unit
    def test_preserves_npm_scoped_name_drops_version(self, pg):
        """Scenario: a scoped @scope/name keeps its scope, loses its version."""
        assert pg.parse_packages("npm install @types/node@20.1.0") == [
            ("npm", "@types/node")
        ]

    @pytest.mark.unit
    def test_bare_version_token_yields_no_package(self, pg):
        """Scenario: a token that is only a version specifier is dropped."""
        assert pg.parse_packages("pip install ==1.0") == []


class TestTypoDistance:
    """Feature: edit distance for typosquat detection.

    ``nearest_known`` ranks candidates by this distance. The cases pin the
    function that decides a verdict, adjacent swaps included.
    """

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "a,b,expected",
        [
            ("requests", "requests", 0),
            ("requests", "reqeusts", 1),
            ("numpy", "nmupy", 1),
            ("numpy", "numpi", 1),
            ("ab", "ba", 1),
            ("abc", "", 3),
            ("", "abc", 3),
            ("", "", 0),
        ],
    )
    def test_an_adjacent_swap_costs_one_edit(self, pg, a, b, expected):
        assert pg.typo_distance(a, b) == expected

    @pytest.mark.unit
    def test_the_module_exports_one_edit_distance(self, pg):
        """A second, unused distance function would drift from this one."""
        assert "typo_distance" in pg.__all__
        assert not hasattr(pg, "levenshtein")
        assert not hasattr(pg, "_typo_distance")


class TestNearestKnown:
    """Feature: flag names suspiciously close to a popular package."""

    @pytest.mark.unit
    def test_typo_of_popular_pkg_is_flagged(self, pg):
        assert pg.nearest_known("reqeusts", "pypi") == "requests"

    @pytest.mark.unit
    def test_known_pkg_itself_is_not_flagged(self, pg):
        assert pg.nearest_known("requests", "pypi") is None

    @pytest.mark.unit
    def test_distant_name_is_not_flagged(self, pg):
        assert pg.nearest_known("my-internal-tool-xyz", "pypi") is None


class TestPypiNamesCompareAfterNormalization:
    """PEP 503 spellings of one project are one name.

    PyPI compares names after lowercasing and collapsing runs of
    ``-``, ``_`` and ``.`` to ``-``, so ``scikit_learn`` and ``Requests``
    install the same projects as ``scikit-learn`` and ``requests``.
    """

    @pytest.mark.unit
    @pytest.mark.parametrize("name", ["scikit_learn", "Requests", "Scikit.Learn"])
    def test_an_equivalent_spelling_is_not_a_typosquat(self, pg, name):
        assert pg.nearest_known(name, "pypi") is None
        assert pg.assess_packages(f"pip install {name}") == []

    @pytest.mark.unit
    def test_a_real_typo_is_still_flagged_after_normalizing(self, pg):
        assert pg.nearest_known("Reqeusts", "pypi") == "requests"

    @pytest.mark.unit
    def test_npm_names_are_compared_as_written(self, pg):
        """Normalization is PyPI's rule, not npm's."""
        assert pg.nearest_known("React", "npm") == "react"

    @pytest.mark.unit
    def test_every_known_pypi_name_is_already_normalized(self, pg):
        known = pg.KNOWN_POPULAR["pypi"]
        assert all(pg.normalize_name(n, "pypi") == n for n in known)


class TestAssessPackages:
    """Feature: classify each package as ok, typosquat, or nonexistent."""

    @pytest.mark.unit
    def test_typosquat_detected_without_network(self, pg):
        findings = pg.assess_packages("pip install reqeusts", registry_fn=None)
        assert len(findings) == 1
        assert findings[0]["kind"] == "typosquat"
        assert findings[0]["name"] == "reqeusts"
        assert "requests" in findings[0]["detail"]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("command", "expected"),
        [
            ("uv add --no-binary evilpkg", [("pypi", "evilpkg")]),
            ("uv add --only-binary evilpkg", [("pypi", "evilpkg")]),
            ("uv tool install --report evilpkg", [("pypi", "evilpkg")]),
            ("poetry add --prerelease evilpkg", [("pypi", "evilpkg")]),
            ("pnpm add --omit evilpkg", [("npm", "evilpkg")]),
            ("yarn add --include evilpkg", [("npm", "evilpkg")]),
            ("bun add --omit evilpkg", [("npm", "evilpkg")]),
            ("/usr/local/bin/pnpm add -w evilpkg", [("npm", "evilpkg")]),
        ],
    )
    def test_a_bare_switch_under_this_installer_does_not_hide_the_package(
        self, pg, command, expected
    ):
        """A flag that takes a value elsewhere must not skip a name here."""
        assert pg.parse_packages(command) == expected

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "command",
        [
            "npm install preact",
            "pip install torchx",
        ],
    )
    def test_an_established_near_neighbor_is_not_a_typosquat(self, pg, command):
        """A real package one edit from a popular name passes without a probe."""
        assert pg.assess_packages(command, registry_fn=None) == []

    @pytest.mark.unit
    @pytest.mark.parametrize("command", ["pip install jinja", "cargo add future"])
    def test_an_abandoned_lookalike_is_still_a_typosquat(self, pg, command):
        """Jinja (2008) and future (0.0.0) are the slips for jinja2 and futures."""
        findings = pg.assess_packages(command, registry_fn=None)
        assert [f["kind"] for f in findings] == ["typosquat"]

    @pytest.mark.unit
    def test_known_popular_package_passes_clean(self, pg):
        # requests is known-popular, so no network call and no finding.
        findings = pg.assess_packages("pip install requests", registry_fn=None)
        assert findings == []

    @pytest.mark.unit
    def test_nonexistent_package_flagged_via_registry(self, pg):
        # registry_fn returns False => definitively absent => hallucination.
        def fake_registry(name, ecosystem):
            return False

        findings = pg.assess_packages(
            "pip install totally-made-up-pkg-9000", registry_fn=fake_registry
        )
        assert len(findings) == 1
        assert findings[0]["kind"] == "nonexistent"

    @pytest.mark.unit
    def test_unknown_but_real_package_passes(self, pg):
        def fake_registry(name, ecosystem):
            return True

        findings = pg.assess_packages(
            "pip install some-real-but-niche-lib", registry_fn=fake_registry
        )
        assert findings == []

    @pytest.mark.unit
    def test_unknown_name_without_registry_is_silent(self, pg):
        """Scenario: with no registry_fn, an unknown non-typo name is not flagged.

        Offline-only mode relies on the typosquat signal alone. A name
        that is neither known-popular nor a typo produces no finding.
        """
        findings = pg.assess_packages(
            "pip install some-niche-internal-lib", registry_fn=None
        )
        assert findings == []

    @pytest.mark.unit
    def test_offline_unknown_package_is_unverified_not_blocked(self, pg):
        def offline_registry(name, ecosystem):
            return None  # could not determine

        findings = pg.assess_packages(
            "pip install some-niche-lib", registry_fn=offline_registry
        )
        # Unverified is reported but is not a hard nonexistent finding.
        assert all(f["kind"] != "nonexistent" for f in findings)


class TestRegistryLookupBudget:
    """A long install list must not outlive the hook's PreToolUse cap.

    guard_package_hallucination declares an 8s cap in hooks.json and spends
    up to _REGISTRY_TIMEOUT (1.5s) per unresolved name. With no cap on the
    count, six unknown packages exceeded the budget, and a killed PreToolUse
    hook emits no decision at all: the same as having no gate, arriving
    exactly when a long list makes a hallucinated name most likely.
    """

    @pytest.mark.unit
    def test_names_past_the_budget_are_reported_without_a_lookup(
        self, pg, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Once the budget is spent, remaining names skip the registry."""
        calls: list[str] = []
        clock = {"now": 0.0}

        def registry_fn(name: str, ecosystem: str) -> bool | None:
            calls.append(name)
            clock["now"] += 10.0  # one lookup exhausts the budget
            return True

        monkeypatch.setattr(pg.time, "monotonic", lambda: clock["now"])
        findings = pg.assess_packages(
            "pip install zzzfirstpkg zzzsecondpkg zzzthirdpkg",
            registry_fn=registry_fn,
            budget_seconds=1.0,
        )

        assert len(calls) == 1, (
            "the budget did not stop the loop; every unresolved name was "
            f"probed: {calls}"
        )
        unverified = [f for f in findings if f["kind"] == "unverified"]
        assert len(unverified) == 2
        assert all("budget" in f["detail"] for f in unverified)

    @pytest.mark.unit
    def test_no_budget_means_every_name_is_still_checked(self, pg) -> None:
        """The library default must stay unbounded for non-hook callers."""
        calls: list[str] = []

        def registry_fn(name: str, ecosystem: str) -> bool | None:
            calls.append(name)
            return True

        pg.assess_packages(
            "pip install zzzfirstpkg zzzsecondpkg zzzthirdpkg",
            registry_fn=registry_fn,
        )
        assert len(calls) == 3

    @pytest.mark.unit
    def test_hook_budget_fits_inside_its_declared_cap(self, pg) -> None:
        """Budget plus one in-flight lookup must stay under the 8s cap."""
        import json

        hooks_root = Path(pg.__file__).resolve().parent.parent
        sys.path.insert(0, str(hooks_root))
        import guard_package_hallucination as guard

        manifest = json.loads((hooks_root / "hooks.json").read_text(encoding="utf-8"))
        caps = [
            entry["timeout"]
            for groups in manifest["hooks"].values()
            for group in groups
            for entry in group.get("hooks", [])
            if "guard_package_hallucination" in entry.get("command", "")
        ]
        assert caps, "the guard is not registered in hooks.json"
        worst_case = guard._REGISTRY_BUDGET_SECONDS + guard._REGISTRY_TIMEOUT
        assert worst_case < min(caps), (
            f"worst case {worst_case}s meets or exceeds the {min(caps)}s cap; "
            f"a killed PreToolUse hook is the same as no gate"
        )


@pytest.mark.parametrize(
    "command",
    [
        "pip install requests && python app.py",
        "pip install requests || echo failed",
        "pip install requests; pytest -q",
        "pip install requests | tee install.log",
        "pip install requests &",
        "pip install requests\npytest -q",
    ],
)
def test_parse_packages_stops_at_the_end_of_the_install_command(
    pg, command: str
) -> None:
    """Whatever follows a shell separator is another command, not a package."""
    assert pg.parse_packages(command) == [("pypi", "requests")]


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    [
        "pip install requests && pip install evilpkg",
        "pip install requests; pip install evilpkg",
        "pip install requests || pip install evilpkg",
        "pip install requests | pip install evilpkg",
    ],
)
def test_parse_packages_checks_every_chained_install(pg, command: str) -> None:
    """A second install after a separator is fetched too, so it is checked."""
    assert pg.parse_packages(command) == [("pypi", "requests"), ("pypi", "evilpkg")]


@pytest.mark.unit
def test_parse_packages_finds_an_install_after_a_leading_command(pg) -> None:
    """An install need not be the first command in the chain."""
    assert pg.parse_packages("cd /tmp && npm install left-pad") == [("npm", "left-pad")]


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    [
        "pip install requests 2>&1",
        "pip install requests 2>&1 | tail -5",
        "pip install requests > install.log",
        "pip install requests >> install.log 2>&1",
        "pip install requests >install.log",
        "pip install requests < /dev/null",
        "pip install requests &> install.log",
        "pip install requests  # pin later",
    ],
)
def test_parse_packages_does_not_read_a_redirect_or_comment_as_a_package(
    pg, command: str
) -> None:
    """`2>&1` named a package `2`, and a redirect target named a package."""
    assert pg.parse_packages(command) == [("pypi", "requests")]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (
            "pip install git+https://github.com/x/y.git#egg=y fakepkgzz",
            [("pypi", "fakepkgzz")],
        ),
        (
            "pip install requests#x fakepkgzz",
            [("pypi", "requests#x"), ("pypi", "fakepkgzz")],
        ),
    ],
)
def test_parse_packages_reads_past_a_hash_inside_a_word(
    pg, command: str, expected: list
) -> None:
    """The shell starts a comment only at a `#` that opens a word.

    A mid-word `#` such as a `#egg=` fragment ended parsing, and every
    package after it was installed unchecked.
    """
    assert pg.parse_packages(command) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    [
        "(pip install reqeusts)",
        "echo $(pip install reqeusts)",
        "echo `pip install reqeusts`",
        "sudo pip install reqeusts",
        "sudo -H pip install reqeusts",
        "sudo -u root pip install reqeusts",
        "env X=1 pip install reqeusts",
        "PIP_INDEX_URL=https://x.example/simple pip install reqeusts",
        'pip install "reqeusts"',
        "pip install 'reqeusts'",
    ],
)
def test_a_typosquat_is_flagged_wherever_the_install_runs(pg, command: str) -> None:
    """Subshells, sudo, env prefixes and quoted names all still fetch the name."""
    findings = pg.assess_packages(command, registry_fn=None)
    assert [(f["name"], f["kind"]) for f in findings] == [("reqeusts", "typosquat")]


class TestLegitimateNeighborsAreNotTyposquats:
    """Short real names sit within an edit or two of popular ones."""

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "command", ["pip install numba", "pip install scapy", "cargo add sync"]
    )
    def test_a_real_neighbor_is_not_blocked(self, pg, command):
        kinds = {f["kind"] for f in pg.assess_packages(command)}
        assert "typosquat" not in kinds

    @pytest.mark.unit
    @pytest.mark.parametrize("name", ["reqeusts", "nmupy", "djnago"])
    def test_a_real_typo_of_a_long_enough_name_is_still_caught(self, pg, name):
        assert pg.nearest_known(name, "pypi") is not None


class TestNonRegistryTokens:
    """Extras and local archives are not registry names."""

    @pytest.mark.unit
    def test_extras_are_stripped_from_the_name(self, pg):
        assert pg.parse_packages('pip install "requests[security]"') == [
            ("pypi", "requests")
        ]

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "token", ["dist/foo-1.0-py3-none-any.whl", "foo.tar.gz", "foo-1.0.zip"]
    )
    def test_a_local_archive_is_not_looked_up(self, pg, token):
        assert pg.parse_packages(f"pip install {token}") == []


class TestWorkspaceFlagPerInstaller:
    """`-w` takes a value for npm and is a bare switch for pnpm."""

    @pytest.mark.unit
    def test_pnpm_workspace_root_switch_does_not_hide_the_package(self, pg) -> None:
        """`pnpm add -w pkgx` installs pkgx at the workspace root."""
        assert pg.parse_packages("pnpm add -w pkgx") == [("npm", "pkgx")]

    @pytest.mark.unit
    def test_npm_workspace_flag_still_consumes_its_value(self, pg) -> None:
        """`npm i -w ws pkgx` names workspace ws, then installs pkgx."""
        assert pg.parse_packages("npm i -w ws pkgx") == [("npm", "pkgx")]


@pytest.mark.unit
@pytest.mark.parametrize(
    "command",
    ["pip install reqeusts", "npm i lodashh", "pip install nunpy"],
)
def test_typosquat_that_exists_in_registry_stays_hard(pg, command):
    """A registered typosquat is the attack, so a registry hit is no excuse.

    The registry check once downgraded these to a warning that blocking
    mode never enforced.
    """
    findings = pg.assess_packages(command, registry_fn=lambda name, ecosystem: True)
    assert [f["kind"] for f in findings] == ["typosquat"]


@pytest.mark.unit
def test_registered_package_with_no_popular_neighbor_is_not_flagged(pg):
    """Only edit distance to a popular name makes a typosquat suspect."""
    findings = pg.assess_packages(
        "pip install zorblax-telemetry", registry_fn=lambda name, ecosystem: True
    )
    assert findings == []


@pytest.mark.unit
def test_typosquat_suspect_missing_from_registry_stays_hard(pg):
    findings = pg.assess_packages(
        "pip install reqeusts", registry_fn=lambda name, ecosystem: False
    )
    assert [f["kind"] for f in findings] == ["typosquat"]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (".venv/bin/pip install reqeusts", [("pypi", "reqeusts")]),
        ("/usr/bin/python3 -m pip install reqeusts", [("pypi", "reqeusts")]),
        ("/opt/homebrew/bin/npm install lodsh", [("npm", "lodsh")]),
        ("~/.cargo/bin/cargo add serdee", [("crates", "serdee")]),
    ],
)
def test_path_qualified_installers_are_parsed(pg, command, expected):
    """A path before pip/python/npm parsed to [], so nothing was checked (IMB-4)."""
    assert pg.parse_packages(command) == expected


@pytest.mark.parametrize(
    "command",
    [
        'bash -c "pip install evilpkg"',
        "sh -c 'npm install evilpkg && echo ok'",
        'zsh -lc "uv pip install evilpkg"',
    ],
)
def test_shell_wrapped_installers_are_parsed(pg, command: str) -> None:
    """`bash -c "pip install x"` read as a bash command, not an install (IMB-4)."""
    assert any(name == "evilpkg" for _eco, name in pg.parse_packages(command))


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("pip3.11 install evilpkg", [("pypi", "evilpkg")]),
        ("pip -q install evilpkg", [("pypi", "evilpkg")]),
        ("pip --proxy http://p:8080 install evilpkg", [("pypi", "evilpkg")]),
        ("python3 -m pip --isolated install evilpkg", [("pypi", "evilpkg")]),
        ("timeout 60 pip install evilpkg", [("pypi", "evilpkg")]),
        ("nice -n 5 pip install evilpkg", [("pypi", "evilpkg")]),
        ("xargs pip install evilpkg", [("pypi", "evilpkg")]),
        ("xargs -n 1 pip install evilpkg", [("pypi", "evilpkg")]),
        ('bash -e -c "pip install evilpkg"', [("pypi", "evilpkg")]),
        ("bash -e -o pipefail -c 'pip install evilpkg'", [("pypi", "evilpkg")]),
        ("pipx install evilpkg", [("pypi", "evilpkg")]),
        ("uv tool install evilpkg", [("pypi", "evilpkg")]),
        ("bun add evilpkg", [("npm", "evilpkg")]),
    ],
)
def test_installs_behind_versions_options_and_wrappers_are_parsed(
    pg, command, expected
):
    """Each of these fetched a package the guard never checked (S10)."""
    assert pg.parse_packages(command) == expected


def test_bun_and_uv_tool_commands_that_fetch_nothing_parse_to_nothing(pg) -> None:
    assert pg.parse_packages("bun run build") == []
    assert pg.parse_packages("uv tool list") == []


def test_escaped_quotes_in_a_double_quoted_script_stay_in_one_token(pg) -> None:
    """An escaped quote ended the script early and parsed a backslashed name (F4)."""
    command = 'bash -c "pip install \\"evilpkg>=1\\" otherpkg"'
    assert pg.parse_packages(command) == [("pypi", "evilpkg"), ("pypi", "otherpkg")]
