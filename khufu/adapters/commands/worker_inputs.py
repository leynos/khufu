"""Derive the exact worker environment from account data.

The service launcher and the worker check both use worker_environment, so a
launched worker starts with the values that the check requires.
"""

import dataclasses as dc
import os
import pwd
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc


class WorkerPolicyError(ValueError):
    """The supplied execution conditions do not authorize creation."""


class WorkerInspectionError(OSError):
    """Host evidence could not be collected reliably."""


@dc.dataclass(frozen=True, slots=True)
class Account:
    """Worker account and absolute home supplied by the process entry point."""

    uid: int
    name: str
    home: str


@dc.dataclass(frozen=True, slots=True)
class Worker:
    """A fixed selection and a live mapping for detecting process changes."""

    account: Account
    environment: cabc.Mapping[str, str] = dc.field(repr=False)
    search_path: str
    platform: str


def current_account() -> Account:
    """Look up the invoking account, for example current_account().uid.

    Returns
    -------
    Account
        The effective user's identity, name and home.

    Raises
    ------
    WorkerInspectionError
        If the system account database has no such user.
    """
    try:
        uid = os.geteuid()
        entry = pwd.getpwuid(uid)
    except KeyError, OSError:
        msg = "Cannot inspect worker account or platform"
        raise WorkerInspectionError(msg) from None
    return Account(uid, entry.pw_name, entry.pw_dir)


def worker_environment(account: Account) -> dict[str, str]:
    """Derive the worker values from the account, never the launching client.

    Returns
    -------
    dict[str,str]
        For example, only the system directory and account's local bin
        directory participate in command selection.

    Raises
    ------
    WorkerPolicyError
        If the worker runs as root or has an invalid account directory.
    """
    home = Path(account.home)
    safe_home = home.is_absolute() and ".." not in home.parts
    if not all((account.uid > 0, safe_home, ":" not in str(home))):
        msg = "Invalid creation worker environment"
        raise WorkerPolicyError(msg)
    runtime = f"/run/user/{account.uid}"
    return {
        "HOME": str(home),
        "USER": account.name,
        "PATH": f"/usr/bin:{home}/.local/bin",
        "XDG_RUNTIME_DIR": runtime,
        "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus",
        "LC_CTYPE": "C.UTF-8",
    }
