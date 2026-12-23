"""``skrills-install`` records the hash ``skrills-verify`` checks against.

Only ``skrills-build`` wrote ``.skrills-version``. After an install the
file was missing, so verify failed on a good binary, or it held the hash
of an earlier build, so verify compared against a binary no longer
there. Build also swallowed a binary that cannot print its version with
``|| true``.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def _make(target: str, repo: Path, out: Path, path_dir: Path | None = None):
    env = os.environ.copy()
    if path_dir is not None:
        env["PATH"] = f"{path_dir}{os.pathsep}{env['PATH']}"
    return subprocess.run(
        [
            "make",
            target,
            f"SKRILLS_REPO={repo}",
            f"SKRILLS_BIN={out / 'skrills'}",
            f"SKRILLS_VERSION_FILE={out / '.skrills-version'}",
        ],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
        check=False,
    )


def _tree(tmp_path: Path, binary: str) -> tuple[Path, Path]:
    repo = tmp_path / "skrills"
    release = repo / "target" / "release"
    release.mkdir(parents=True)
    (repo / "Cargo.toml").write_text("[package]\n")
    built = release / "skrills"
    built.write_text(binary)
    built.chmod(0o755)
    out = tmp_path / "out"
    out.mkdir()
    return repo, out


def test_install_then_verify_passes(tmp_path: Path) -> None:
    repo, out = _tree(tmp_path, '#!/bin/sh\necho "skrills 9.9.9"\n')
    installed = _make("skrills-install", repo, out)
    assert installed.returncode == 0, installed.stdout + installed.stderr
    assert (out / ".skrills-version").read_text().startswith("skrills 9.9.9\n")
    verified = _make("skrills-verify", repo, out)
    assert verified.returncode == 0, verified.stdout + verified.stderr


def test_build_fails_when_the_binary_cannot_report_its_version(
    tmp_path: Path,
) -> None:
    repo, out = _tree(tmp_path, "#!/bin/sh\nexit 3\n")
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    cargo = fake_bin / "cargo"
    cargo.write_text("#!/bin/sh\nexit 0\n")
    cargo.chmod(0o755)
    built = _make("skrills-build", repo, out, path_dir=fake_bin)
    assert built.returncode != 0, built.stdout + built.stderr
