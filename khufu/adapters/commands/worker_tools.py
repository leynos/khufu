"""Resolve worker tools by explicit path and compare trusted file identities."""

import shutil
import stat
from pathlib import Path

from khufu.adapters.commands.worker_inputs import (
    WorkerInspectionError,
    WorkerPolicyError,
)

_TOOLS = ("printf", "kind", "kubectl", "podman", "helm")
type _Tool = tuple[int, int, int, int, int]


def trusted(path: Path, uid: int) -> bool:
    """Reject symlinks, foreign ownership and shared write access.

    Returns
    -------
    bool
        True for a protected file or directory.
    """
    info = path.lstat()
    return (
        info.st_uid in {0, uid}
        and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        and not stat.S_ISLNK(info.st_mode)
    )


def _selection(program: str, uid: int, search_path: str) -> _Tool:
    """Capture the exact selected tool's filesystem identity.

    Returns
    -------
    _Tool
        Metadata excluding access time, which execution itself can alter.

    Raises
    ------
    WorkerPolicyError
        If the selected executable has an unsafe path.
    """
    selected = shutil.which(program, path=search_path)
    if selected:
        path = Path(selected)
        if all(trusted(p, uid) for p in (path, *path.parents)):
            info = path.stat()
            if stat.S_ISREG(info.st_mode):
                return (
                    info.st_dev,
                    info.st_ino,
                    info.st_size,
                    info.st_mtime_ns,
                    info.st_ctime_ns,
                )
    msg = "Untrusted worker executable"
    raise WorkerPolicyError(msg)


def identities(uid: int, search_path: str) -> tuple[_Tool, ...]:
    """Check all catalogue tool paths.

    Returns
    -------
    tuple[_Tool,...]
        Tool identities in catalogue order.

    Raises
    ------
    WorkerInspectionError
        If a filesystem observation failed.
    """
    try:
        return tuple(_selection(program, uid, search_path) for program in _TOOLS)
    except OSError:
        msg = "Cannot inspect worker executables"
        raise WorkerInspectionError(msg) from None
