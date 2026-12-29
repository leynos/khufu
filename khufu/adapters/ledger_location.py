"""Protect private, local state before the ledger adapter opens SQLite.

Check ancestry, actual mount identity, permissions and aliases for database
files and objects. Only the writer may create the directory or database.
"""

import os
import stat
from pathlib import Path

from khufu.domain.ledger import Digest, LedgerError


def _mount_ids(fd: int) -> set[str]:
    """Read kernel mount identifiers for the opened path.

    Returns
    -------
    set[str]
        Mount identifiers reported for the descriptor.
    """
    info = Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="utf-8").splitlines()
    return {line.split()[1] for line in info if line.startswith("mnt_id:")}


def _local_mount(fd: int) -> bool:
    """Resolve the current namespace's mount type for a pinned descriptor.

    Returns
    -------
    bool
        True for exactly one recognized local mount.
    """
    ids = _mount_ids(fd)
    mounts = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
    kinds = [
        line.split(" - ")[1].split()[0] for line in mounts if line.split()[0] in ids
    ]
    return len(kinds) == 1 and kinds[0] in {"ext4", "xfs", "btrfs", "f2fs", "zfs"}


def _local(path: Path) -> bool:
    """Identify the actual mount, including bind mounts, via a file descriptor.

    Returns
    -------
    bool
        Whether a known local filesystem backs this path.
    """
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        return _local_mount(fd)
    finally:
        os.close(fd)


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


def _check_database_files(path: Path) -> None:
    """Validate the database and all SQLite companions before opening any."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        child = path.with_name(path.name + suffix)
        if child.exists(follow_symlinks=False):
            _private(child, stat.S_IFREG | 0o600)


def prepare(directory: Path, *, create: bool = True) -> Path:
    """Prepare a private local ledger, for example prepare(state).

    Returns
    -------
    Path
        The validated database filename.

    Raises
    ------
    LedgerError
        On missing read-only storage or unsafe objects.
    """
    _check_path(directory)
    if create:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    elif not (directory / "ledger.db").exists(follow_symlinks=False):
        message = "ledger missing"
        raise LedgerError(message)
    _private(directory, stat.S_IFDIR | 0o700)
    path = directory / "ledger.db"
    _check_database_files(path)
    if create and not path.exists(follow_symlinks=False):
        path.touch(mode=0o600, exist_ok=False)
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
