"""Preserve unavailable Linux metadata separately from confirmed absence.

Protect host_files and host_storage against false absence diagnoses.
"""

import os
import stat
import typing as typ

from khufu.domain.preflight import Unmet

if typ.TYPE_CHECKING:
    from pathlib import Path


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
