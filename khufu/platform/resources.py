"""Own the release-only platform lock boundary.

Ordinary use cannot supply a path or replace the packaged resource. The
current build has no qualification verifier, so even valid data fails closed.
"""

import typing as typ
from importlib.resources import files

from khufu.platform.lock import PlatformLock


def load_lock() -> typ.Never:
    """Check the packaged lock before admission, without external discovery.

    For example, a wheel with no lock raises PLATFORM_LOCK_UNAVAILABLE.
    PlatformLock propagates INVALID_PLATFORM_LOCK for malformed data.

    Raises
    ------
    ValueError
        If the package data is unavailable or lacks verified evidence.
    """
    try:
        source = files("khufu.platform").joinpath("platform.lock.toml").read_bytes()
    except OSError:
        msg = "PLATFORM_LOCK_UNAVAILABLE"
        raise ValueError(msg) from None
    PlatformLock(source)
    msg = "UNQUALIFIED_PLATFORM_LOCK"
    raise ValueError(msg)
