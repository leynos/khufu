"""Protect kind command selection from inherited settings and stale versions.

The creation adapter calls revalidate before starting its Cuprum pipeline.
worker_environment derives a fixed path from the invoking account. Doctor
collects fresh readings and the domain checks the frozen request against them.
"""

import os
import pwd
import shutil
import stat
from pathlib import Path

from khufu.adapters import doctor
from khufu.domain.environment import Creation, freeze
from khufu.domain.preflight import assess, unconfirmed

_TOOLS = ("printf", "kind", "kubectl", "podman", "helm")
_SYSTEM = Path("/usr/bin")
type _Tool = tuple[int, int, int, int, int]


def worker_environment() -> dict[str, str]:
    """Derive the worker values from the account, never the launching client.

    Returns
    -------
    dict[str,str]
        For example, only the system directory and account's local bin
        directory participate in command selection.

    Raises
    ------
    ValueError
        If the worker runs as root or has an invalid account directory.
    """
    uid = os.geteuid()
    account = pwd.getpwuid(uid)
    home = Path(account.pw_dir)
    safe_home = home.is_absolute() and ".." not in home.parts
    if not all((uid, safe_home, ":" not in str(home))):
        msg = "Invalid creation worker environment"
        raise ValueError(msg)
    runtime = f"/run/user/{uid}"
    return {
        "HOME": str(home),
        "USER": account.pw_name,
        "PATH": f"{_SYSTEM}:{home}/.local/bin",
        "XDG_RUNTIME_DIR": runtime,
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus",
        "LC_CTYPE": "C.UTF-8",
    }


def _trusted(path: Path) -> bool:
    """Reject symlinks, foreign ownership and shared write access.

    Returns
    -------
    bool
        True only for a protected file or directory.
    """
    info = path.lstat()
    return (
        info.st_uid in {0, os.geteuid()}
        and not info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
        and not stat.S_ISLNK(info.st_mode)
    )


def _selection(program: str) -> _Tool:
    """Capture the exact selected tool's filesystem identity.

    Returns
    -------
    _Tool
        Metadata excluding access time, which execution itself can alter.

    Raises
    ------
    ValueError
        If the selected executable has an unsafe path.
    """
    selected = shutil.which(program)
    if selected:
        path = Path(selected)
        if path.is_file() and all(_trusted(p) for p in (path, *path.parents)):
            info = path.stat()
            return (
                info.st_dev,
                info.st_ino,
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
            )
    msg = "Untrusted worker executable"
    raise ValueError(msg)


def _tools() -> tuple[_Tool, ...]:
    """Require the whole process environment to match before resolving tools.

    Returns
    -------
    tuple[_Tool,...]
        Tool selection in catalogue order.

    Raises
    ------
    ValueError
        On any inherited override or unexpected value.
    """
    if dict(os.environ) != worker_environment():
        msg = "Unexpected worker environment"
        raise ValueError(msg)
    return tuple(_selection(program) for program in _TOOLS)


async def revalidate(request: Creation) -> None:
    """Reconstruct the request using fresh doctor observations in the worker.

    Raises
    ------
    ValueError
        For example, a worker tool upgrade invalidates the previous request.
    """
    selected = _tools()
    source = doctor.collect(os.geteuid(), os.environ)
    readings = await doctor.inspect_async(source)
    if unconfirmed(readings) or any(f.status == "failed" for f in assess(readings)):
        msg = "Worker prerequisites changed"
        raise ValueError(msg)
    platform = "linux/amd64" if os.uname().machine == "x86_64" else "unsupported"
    current = freeze(request.environment_id, readings, platform)
    if current != request or selected != _tools():
        msg = "Creation inputs changed"
        raise ValueError(msg)
