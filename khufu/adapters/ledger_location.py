"""Validate Linux mount identity and private ledger storage before SQLite."""

import os
import stat
from pathlib import Path

from khufu.domain.ledger import Digest, LedgerError


def _local(path: Path) -> bool:
    """Identify the actual mount, including bind mounts, via a file descriptor.

    Returns
    -------
    bool
        Whether a known local filesystem backs this path.
    """
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        info = Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="utf-8").splitlines()
        ids = {line.split()[1] for line in info if line.startswith("mnt_id:")}
        mounts = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        kinds = [
            line.split(" - ")[1].split()[0] for line in mounts if line.split()[0] in ids
        ]
        return len(kinds) == 1 and kinds[0] in {"ext4", "xfs", "btrfs", "f2fs", "zfs"}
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


def _check_path(path: Path) -> None:
    """Reject symlinks, repository ancestors and non-local filesystems.

    Raises
    ------
    LedgerError
        If storage cannot safely be created here.
    """
    backing = Path(path.anchor)
    for parent in (*reversed(path.parents), path):
        if not parent.exists(follow_symlinks=False):
            break
        backing = parent
        _check_ancestor(parent)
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


def prepare(directory: Path) -> Path:
    """Prepare a private local ledger, for example prepare(ledger_directory()).

    Returns
    -------
    Path
        The validated database filename.

    Raises
    ------
    LedgerError
        For ambiguous directory paths.
    """
    if not directory.is_absolute() or ".." in directory.parts:
        message = "invalid ledger path"
        raise LedgerError(message)
    _check_path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    _private(directory, stat.S_IFDIR | 0o700)
    path = directory / "ledger.db"
    for suffix in ("", "-wal", "-shm", "-journal"):
        child = directory / (path.name + suffix)
        if child.exists(follow_symlinks=False):
            _private(child, stat.S_IFREG | 0o600)
    if not path.exists(follow_symlinks=False):
        path.touch(mode=0o600, exist_ok=False)
    return path


def resolve(directory: Path, reference: Digest) -> bytes:
    """Verify an immutable object, for example resolve(cache, plan.plan).

    Returns
    -------
    bytes
        Canonical object bytes verified against their content address.

    Raises
    ------
    LedgerError
        If the object is unsafe, missing or different.
    """
    try:
        _check_path(directory)
        _private(directory, stat.S_IFDIR | 0o700)
        path = directory / reference.value.hex()
        _private(path, stat.S_IFREG | 0o600)
        data = path.read_bytes()
    except OSError:
        message = "ledger object unavailable"
        raise LedgerError(message) from None
    if Digest.of(data) != reference:
        message = "ledger object mismatch"
        raise LedgerError(message)
    return data
