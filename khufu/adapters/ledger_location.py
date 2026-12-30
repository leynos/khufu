"""Protect private, local state before the ledger adapter opens SQLite.

Check ancestry, actual mount identity, permissions and aliases for database
files and objects. Only the writer may create the directory or database.
"""

import os
import stat
from pathlib import Path

from khufu.adapters.ledger_mount import is_local as _local
from khufu.domain.ledger import Digest, LedgerError


def _check_ancestor(parent: Path) -> None:
    """Check each existing component independently of its mount type.

    Raises
    ------
    LedgerError
        For a symlink or a repository root.
    """
    if parent.is_symlink():
        message = "unsupported ledger location"
        raise LedgerError(message)
    bare = (parent / "HEAD").exists() and (parent / "objects").exists()
    if bare or (parent / ".git").exists(follow_symlinks=False):
        message = "repository ledger location"
        raise LedgerError(message)


def _existing_ancestor(path: Path) -> Path:
    """Check all existing components before creating missing directories.

    Returns
    -------
    Path
        The deepest existing location backing the proposed path.
    """
    backing = Path(path.anchor)
    for parent in (*reversed(path.parents), path):
        if not parent.exists(follow_symlinks=False):
            break
        backing = parent
        _check_ancestor(parent)
    return backing


def _check_path(path: Path) -> None:
    """Reject symlinks, repository ancestors and non-local filesystems.

    Raises
    ------
    LedgerError
        If storage cannot safely be created here.
    """
    if not path.is_absolute() or ".." in path.parts:
        message = "invalid ledger path"
        raise LedgerError(message)
    backing = _existing_ancestor(path)
    # A nested local mount may live below an unsupported root filesystem.
    # Check before mkdir, then recheck each actual object in _private.
    if not _local(backing):
        message = "unsupported ledger location"
        raise LedgerError(message)


def _private(path: Path, mode: int) -> None:
    """Require private owner-only metadata and no linked database aliases.

    Raises
    ------
    LedgerError
        If an existing object cannot be trusted.
    """
    meta = path.lstat()
    if (meta.st_uid, meta.st_mode) != (os.getuid(), mode) or not _local(path):
        message = "unsafe ledger permissions"
        raise LedgerError(message)
    if stat.S_ISREG(mode) and meta.st_nlink != 1:
        message = "linked ledger file"
        raise LedgerError(message)


def _check_existing_file(path: Path) -> bool:
    """Validate a database file or sidecar if present.

    Returns
    -------
    bool
        True if the inspected path existed and passed the privacy checks.
    """
    if not path.exists(follow_symlinks=False):
        return False
    _private(path, stat.S_IFREG | 0o600)
    return True


def _check_database_files(path: Path) -> bool:
    """Check the database and sidecars before deciding whether to create it.

    Returns
    -------
    bool
        True if the database was absent at inspection, even if a writer races.
    """
    absent = not _check_existing_file(path)
    for suffix in ("-wal", "-shm", "-journal"):
        _check_existing_file(path.with_name(path.name + suffix))
    return absent


def _create_database(path: Path) -> None:
    """Reserve the database name exclusively.

    Raises
    ------
    LedgerError
        If another writer created the database after inspection.
    """
    # A concurrent winner still needs a fresh permissions check on retry.
    try:
        path.touch(mode=0o600, exist_ok=False)
    except FileExistsError:
        message = "ledger busy"
        raise LedgerError(message) from None


def prepare(directory: Path, *, create: bool = True) -> Path:
    """Prepare a private local ledger, for example prepare(state).

    Returns
    -------
    Path
        The validated database filename.

    Raises
    ------
    LedgerError
        On missing read-only storage, unsafe objects or competing creation.
    """
    _check_path(directory)
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not (directory / "ledger.db").exists(follow_symlinks=False):
        message = "ledger missing"
        raise LedgerError(message)
    _private(directory, stat.S_IFDIR | 0o700)
    path = directory / "ledger.db"
    absent = _check_database_files(path)
    if create and absent:
        _create_database(path)
    return path


def read_object(directory: Path, reference: Digest) -> bytes:
    """Read private bytes, for example read_object(cache, plan.plan).

    Returns
    -------
    bytes
        Unverified bytes for the application digest check.

    Raises
    ------
    LedgerError
        If the object path is unsafe or missing.
    """
    try:
        _check_path(directory)
        _private(directory, stat.S_IFDIR | 0o700)
        path = directory / reference.value.hex()
        _private(path, stat.S_IFREG | 0o600)
        return path.read_bytes()
    except OSError:
        message = "ledger object unavailable"
        raise LedgerError(message) from None


def verify_directory(directory: Path) -> None:
    """Check an existing ledger root, for example verify_directory(state).

    Reuse the database location checks for sibling coordination files without
    initializing SQLite or touching the database.
    """
    _check_path(directory)
    _private(directory, stat.S_IFDIR | 0o700)
