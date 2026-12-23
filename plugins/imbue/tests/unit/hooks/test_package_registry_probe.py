"""The registry half of the package-hallucination guard.

The existing suite runs the hook as a subprocess with
``IMBUE_PKG_REGISTRY_CHECK=0``, which is what keeps it hermetic and
also means the registry probe has never run under test. That probe is
where the guard decides between "this package does not exist" and "I
could not tell", and the difference is a block versus a warning.

``http.client.HTTPSConnection`` is the network boundary and is the
only thing replaced here. The URL builder and the response classification are the real
functions.
"""

from __future__ import annotations

import http.client
import importlib.util
import socket
import threading
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[5]
HOOK = REPO_ROOT / "plugins" / "imbue" / "hooks" / "guard_package_hallucination.py"


def _module():
    """Load the hook as a module without registering it on sys.path."""
    spec = importlib.util.spec_from_file_location("guard_package_hallucination", HOOK)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class _Response:
    """An HTTP response carrying one status code."""

    reason = ""

    def __init__(self, status: int, opened: list[str]) -> None:
        self.status = status
        self._opened = opened

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc: object) -> None:
        self._opened.append("closed")


def _connection(status: int | None = None, error: Exception | None = None):
    """Build an HTTPSConnection stand-in that answers or fails once.

    It records every host it was opened for and every request sent,
    so a test can check what reached the wire.
    """
    opened: list[str] = []

    class _Connection(http.client.HTTPConnection):
        def __init__(self, host: str, timeout: float, **_tls: object) -> None:
            super().__init__(host, timeout=timeout)
            opened.append(host)

        def set_tunnel(self, host: str, headers: dict) -> None:
            opened.append(f"tunnel {host}")

        def request(self, method: str, path: str, *_rest: object, **_kw: object):
            opened.append(f"{method} {path}")
            if error is not None:
                raise error

        def getresponse(self) -> _Response:
            assert status is not None
            return _Response(status, opened)

        def close(self) -> None:
            opened.append("closed")

    _Connection.opened = opened
    return _Connection


@pytest.fixture
def guard(monkeypatch: pytest.MonkeyPatch):
    """Load the guard with registry checks enabled and no proxy set."""
    monkeypatch.setenv("IMBUE_PKG_REGISTRY_CHECK", "1")
    for name in ("https_proxy", "HTTPS_PROXY", "no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    return _module()


class TestRegistryUrlIsBuiltOrRefused:
    """Feature: deciding whether a name is checkable at all."""

    @pytest.mark.unit
    @pytest.mark.parametrize("disabled", ["0", "false", "no", " no "])
    def test_disabled_by_environment_yields_no_url(
        self, guard, monkeypatch: pytest.MonkeyPatch, disabled: str
    ) -> None:
        """
        GIVEN IMBUE_PKG_REGISTRY_CHECK set to a disabling value
        WHEN a registry URL is requested
        THEN None comes back and no lookup can follow

        The module docstring offers this switch as the way to run the
        guard offline, so a spelling it failed to recognize would send
        a request from a machine that asked for none.
        """
        monkeypatch.setenv("IMBUE_PKG_REGISTRY_CHECK", disabled)

        assert guard._registry_url("requests", "pypi") is None

    @pytest.mark.unit
    def test_unknown_ecosystem_yields_no_url(self, guard) -> None:
        """
        GIVEN an ecosystem with no registry template
        WHEN a registry URL is requested
        THEN None comes back

        A name parsed out of an installer this guard does not know
        cannot be denied on registry evidence it never had.
        """
        assert guard._registry_url("some-gem", "rubygems") is None

    @pytest.mark.unit
    @pytest.mark.parametrize(
        ("ecosystem", "expected"),
        [
            ("pypi", "https://pypi.org/pypi/requests/json"),
            ("npm", "https://registry.npmjs.org/requests"),
            ("crates", "https://crates.io/api/v1/crates/requests"),
        ],
    )
    def test_each_known_ecosystem_builds_its_https_url(
        self, guard, ecosystem: str, expected: str
    ) -> None:
        """
        GIVEN a known ecosystem
        WHEN a registry URL is requested
        THEN the https URL for that registry is returned
        """
        assert guard._registry_url("requests", ecosystem) == expected

    @pytest.mark.unit
    def test_a_name_carrying_url_syntax_is_quoted(self, guard) -> None:
        """
        GIVEN a package name containing a slash and a query character
        WHEN a registry URL is requested
        THEN those characters are percent-encoded

        The name comes from a command the agent proposed, so an
        unquoted one could reach a different path on the registry host
        than the name it claims to check.
        """
        url = guard._registry_url("evil/../?x=1", "pypi")

        assert url == "https://pypi.org/pypi/evil%2F..%2F%3Fx%3D1/json"


class TestRegistryAnswerIsClassified:
    """Feature: absent, present, or could not tell."""

    @pytest.mark.unit
    def test_a_2xx_response_confirms_the_package(
        self, guard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN a registry that answers 200
        WHEN the package is probed
        THEN it is reported as existing
        """
        connection = _connection(status=200)
        monkeypatch.setattr(guard.http.client, "HTTPSConnection", connection)

        assert guard._registry_exists("requests", "pypi") is True
        assert connection.opened == [
            "pypi.org",
            "GET /pypi/requests/json",
            "closed",
        ]

    @pytest.mark.unit
    def test_a_404_denies_the_package(
        self, guard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN a registry that answers 404
        WHEN the package is probed
        THEN it is reported as absent

        This is the one answer that can escalate a finding to a block,
        so it must not be reachable from any other status.
        """
        monkeypatch.setattr(
            guard.http.client, "HTTPSConnection", _connection(status=404)
        )

        assert guard._registry_exists("reqeusts", "pypi") is False

    @pytest.mark.unit
    @pytest.mark.parametrize("code", [301, 302, 429, 500, 503])
    def test_any_other_status_leaves_the_package_unverified(
        self, guard, monkeypatch: pytest.MonkeyPatch, code: int
    ) -> None:
        """
        GIVEN a registry that answers with a redirect, a rate limit,
              or a server error
        WHEN the package is probed
        THEN the result is None rather than False

        The module docstring promises the guard never blocks on a
        network failure. Treating a 503 as absence would block installs
        of real packages whenever the registry has a bad afternoon. No
        redirect is followed, so a 3xx is also an answer it cannot read.
        """
        monkeypatch.setattr(
            guard.http.client, "HTTPSConnection", _connection(status=code)
        )

        assert guard._registry_exists("requests", "pypi") is None

    @pytest.mark.unit
    @pytest.mark.parametrize(
        "error",
        [
            http.client.RemoteDisconnected("dropped"),
            TimeoutError("slow"),
            OSError("socket gone"),
            ValueError("bad response"),
        ],
        ids=["disconnected", "timeout", "oserror", "valueerror"],
    )
    def test_a_transport_failure_leaves_the_package_unverified(
        self, guard, monkeypatch: pytest.MonkeyPatch, error: Exception
    ) -> None:
        """
        GIVEN a lookup that fails before any status arrives
        WHEN the package is probed
        THEN the result is None

        An agent working offline would otherwise have every install
        denied on the grounds that nothing could be reached.
        """
        connection = _connection(error=error)
        monkeypatch.setattr(guard.http.client, "HTTPSConnection", connection)

        assert guard._registry_exists("requests", "pypi") is None
        assert connection.opened[-1] == "closed"

    @pytest.mark.unit
    def test_an_unbuildable_url_skips_the_lookup_entirely(
        self, guard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN registry checks disabled
        WHEN the package is probed
        THEN None comes back and no connection is opened
        """
        monkeypatch.setenv("IMBUE_PKG_REGISTRY_CHECK", "0")
        connection = _connection(status=200)
        monkeypatch.setattr(guard.http.client, "HTTPSConnection", connection)

        assert guard._registry_exists("requests", "pypi") is None
        assert connection.opened == []


class TestRegistryLookupHonorsTheProxyEnvironment:
    """Feature: the guard still works where only a proxy reaches the net."""

    @pytest.mark.unit
    def test_https_proxy_gets_a_connect_for_the_registry(
        self, guard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN HTTPS_PROXY naming a listener on this machine
        WHEN a package is probed
        THEN the listener is asked to CONNECT to the registry
        """
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(5)
            port = listener.getsockname()[1]
            monkeypatch.setenv("HTTPS_PROXY", f"http://127.0.0.1:{port}")
            asked: list[bytes] = []

            def answer() -> None:
                try:
                    client, _ = listener.accept()
                except OSError:  # no connection arrived in time
                    return
                with client:
                    asked.append(client.recv(4096))
                    client.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")

            proxy = threading.Thread(target=answer)
            proxy.start()
            result = guard._registry_exists("requests", "pypi")
            proxy.join()

        assert asked
        assert asked[0].startswith(b"CONNECT pypi.org:443 ")
        assert result is None

    @pytest.mark.unit
    def test_the_answer_behind_the_proxy_is_classified(
        self, guard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN a proxy that tunnels to a registry answering 404
        WHEN a package is probed
        THEN it is reported as absent
        """
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy.test:3128")
        connection = _connection(status=404)
        monkeypatch.setattr(guard.http.client, "HTTPSConnection", connection)

        assert guard._registry_exists("reqeusts", "pypi") is False
        assert connection.opened[:2] == ["proxy.test:3128", "tunnel pypi.org"]

    @pytest.mark.unit
    def test_no_proxy_connects_directly(
        self, guard, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """
        GIVEN HTTPS_PROXY set and the registry host listed in NO_PROXY
        WHEN a package is probed
        THEN the connection goes to the registry
        """
        monkeypatch.setenv("HTTPS_PROXY", "http://proxy.test:3128")
        monkeypatch.setenv("NO_PROXY", "pypi.org")
        connection = _connection(status=200)
        monkeypatch.setattr(guard.http.client, "HTTPSConnection", connection)

        assert guard._registry_exists("requests", "pypi") is True
        assert connection.opened[0] == "pypi.org"


class TestReasonTextTellsTheOperatorWhatToDo:
    """Feature: the message attached to a finding."""

    @pytest.mark.unit
    def test_shadow_mode_says_the_block_is_coming(self, guard) -> None:
        """
        GIVEN a finding reported under shadow mode
        WHEN the reason is formatted
        THEN it names the finding and says blocking is not yet on

        Shadow mode's whole purpose is a warning the operator can
        calibrate against before flipping VOW_SHADOW_MODE, which needs
        the text to say that is what it is.
        """
        reason = guard._format_reason(
            [{"kind": "typosquat", "detail": "reqeusts is 1 edit from requests"}],
            shadow=True,
        )

        assert "[typosquat] reqeusts is 1 edit from requests" in reason
        assert "VOW_SHADOW_MODE=0" in reason

    @pytest.mark.unit
    def test_blocking_mode_tells_the_operator_to_re_run(self, guard) -> None:
        """
        GIVEN a finding reported with blocking enabled
        WHEN the reason is formatted
        THEN it asks for the name to be verified and the install re-run

        A denial with no next step is a dead end: the operator cannot
        tell whether to fix a typo or override the guard.
        """
        reason = guard._format_reason(
            [{"kind": "nonexistent", "detail": "flask-utils-pro is not on PyPI"}],
            shadow=False,
        )

        assert "[nonexistent] flask-utils-pro is not on PyPI" in reason
        assert "VOW_SHADOW_MODE" not in reason
        assert "re-run the install" in reason

    @pytest.mark.unit
    def test_every_finding_gets_its_own_line(self, guard) -> None:
        """
        GIVEN three findings in one command
        WHEN the reason is formatted
        THEN each appears on its own line under the header

        One install command can name several packages, and a reason
        that reported only the first would hide the rest.
        """
        reason = guard._format_reason(
            [
                {"kind": "typosquat", "detail": "a"},
                {"kind": "nonexistent", "detail": "b"},
                {"kind": "unverified", "detail": "c"},
            ],
            shadow=True,
        )

        assert reason.count("  - [") == 3
