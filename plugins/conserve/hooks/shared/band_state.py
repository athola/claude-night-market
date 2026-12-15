"""Remember the alert band a hook last announced, per session.

PreToolUse and PostToolUse hooks run as a fresh process on every tool
call. A hook that compares a level against fixed thresholds therefore
repeats the same alert on every call for as long as the level stays above
a threshold, which put the same paragraph into context dozens of times a
session. This module records the band each hook last announced so the
hook speaks once per upward crossing, and re-arms when the level drops.

The state lives in a per-user directory (``CONSERVE_STATE_DIR`` overrides
it), one small JSON file per hook kind and session key.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path

# The state path is derived from a session key, so anyone who can read
# the projects directory can predict it. O_NOFOLLOW makes open() fail
# with ELOOP when the final component is a symlink, so a planted link
# cannot redirect a truncating write onto its target, nor feed the hook
# a chosen value (CWE-59). imbue keeps the same defense in
# hooks/shared/vow_utils.py; a plugin cannot import another's hooks, so
# this is a deliberate second copy rather than a shared one.
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)


def state_dir() -> Path:
    """Return the per-user state directory, creating it ``0o700``."""
    override = os.environ.get("CONSERVE_STATE_DIR")
    if override:
        root = Path(override)
    else:
        uid = getattr(os, "geteuid", lambda: 0)()
        root = Path(tempfile.gettempdir()) / f"conserve-{uid}"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return root


def open_private(path: Path, flags: int) -> int:
    """Open *path* refusing symlinks, and refuse a file we do not own."""
    fd = os.open(str(path), flags | _O_NOFOLLOW, 0o600)
    geteuid = getattr(os, "geteuid", None)
    if geteuid is not None and os.fstat(fd).st_uid != geteuid():
        os.close(fd)
        msg = f"{path} is not owned by this user"
        raise OSError(msg)
    return fd


def _band_path(kind: str, key: str) -> Path:
    digest = hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:16]
    return state_dir() / f"{kind}-band-{digest}.json"


def _read_band(path: Path) -> int:
    try:
        fd = open_private(path, os.O_RDONLY)
        with os.fdopen(fd, encoding="utf-8") as fh:
            band = json.loads(fh.read())["band"]
    except (OSError, ValueError, KeyError, TypeError):
        return 0
    return band if isinstance(band, int) else 0


def _write_band(path: Path, band: int) -> None:
    fd = open_private(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"band": band}))


def announce_on_rise(kind: str, key: str | None, band: int) -> bool:
    """Record *band* for *key* and return True when it rose past the last one.

    Band 0 means "nothing to say". A key of None (no session to attribute
    the call to) has no memory, so every non-zero band is announced. When
    the state file cannot be written the hook still announces, so a
    read-only temp directory costs repetition, never a missed alert.
    """
    if not key:
        return band > 0
    try:
        path = _band_path(kind, key)
        last = _read_band(path)
        if band != last:
            _write_band(path, band)
    except OSError:
        return band > 0
    return band > last
