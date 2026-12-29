"""Preserve unavailable Linux metadata separately from confirmed absence.

Protect host_files and host_storage against false absence diagnoses.
"""

import os
import stat
import typing as typ
from pathlib import Path

from khufu.domain.preflight import Unmet

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def podman_root(
    home: Path, env: cabc.Mapping[str, str], *, kind: typ.Literal["config", "store"]
) -> Path | None:
    """Resolve engine directories without following relative selectors.

    Returns
    -------
    Path | None
        For example, an empty configuration selector uses ``home/.config/containers``.
        A relative selector gives no usable root.
    """
    if kind == "config":
        root = Path(env.get("XDG_CONFIG_HOME") or home / ".config")
        suffix = "containers"
    else:
        root = Path(env.get("XDG_DATA_HOME") or home / ".local/share")
        suffix = "containers/storage"
    return root / suffix if root.is_absolute() else None


def marker(path: Path, expected: int) -> bool | None:
    """Check a marker's type without following a final symlink.

    Returns
    -------
    bool | None
        For example, a missing socket is false and inaccessible metadata
        or an unexpected file type is inconclusive.
    """
    try:
        mode = path.stat(follow_symlinks=False).st_mode
    except FileNotFoundError:
        return False
    except OSError:
        return None
    return True if stat.S_IFMT(mode) == expected else None


def directory(path: Path, uid: int, *, private: bool) -> str | bool | None:
    """Reject symlinks, wrong ownership and group or public write access.

    Returns
    -------
    str | bool | None
        True for writable directories or a fixed failure reason.
    """
    if not path.is_absolute():
        return Unmet.MISSING
    try:
        info = path.lstat()
    except FileNotFoundError:
        return Unmet.MISSING
    except OSError:
        return None
    unsafe = 0o077 if private else 0o022
    if any((
        not stat.S_ISDIR(info.st_mode),
        info.st_uid != uid,
        info.st_mode & unsafe,
    )):
        return Unmet.UNSAFE
    if os.access(path, os.W_OK | os.X_OK, effective_ids=True):
        return True
    return Unmet.NOT_WRITABLE
