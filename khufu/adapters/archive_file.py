"""Bind a private Linux archive to its directory and unpublished file identity.

Only the supervised archive adapter uses these identities. The content digest
may change during export and cannot authorize deletion.
"""

import contextlib
import os
import secrets
import typing as typ

from khufu.domain.image_export import ImageMismatchError
from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_ATTRIBUTE = "user.khufu.archive"


@contextlib.contextmanager
def directory(path: Path) -> cabc.Generator[int]:
    """Pin the validated private parent, for example a nonce directory.

    Yields
    ------
    int
        Open directory descriptor for relative operations.

    Raises
    ------
    ImageMismatchError
        The opened parent is no longer private.
    """
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or info.st_mode & 0o077:
            msg = "Unsafe archive directory"
            raise ImageMismatchError(msg)
        yield fd
    finally:
        os.close(fd)


def scope(root: int, path: Path, invocation: str, identity: str) -> Digest:
    """Bind the private directory to the exact build and claimant.

    Returns
    -------
    Digest
        For example, a recreated directory changes this commitment.
    """
    info = os.fstat(root)
    prefix = f"anonymous-v2:{info.st_dev}:{info.st_ino}:{invocation}:{identity}:"
    return Digest.of(prefix.encode() + os.fsencode(path))


def marker(fd: int) -> Digest:
    """Measure creation identity independently from partial content.

    Returns
    -------
    Digest
        A fresh file with a reused inode lacks the original marker.
    """
    info = os.fstat(fd)
    key = f"{info.st_dev}:{info.st_ino}:".encode()
    return Digest.of(key + os.getxattr(fd, _ATTRIBUTE))


@contextlib.contextmanager
def unnamed(root: int, closed: cabc.Callable[[], None]) -> cabc.Generator[int]:
    """Create an unnamed archive before committing its identity.

    Yields
    ------
    int
        A descriptor that vanishes on process death before publication.
    """
    fd = os.open(".", os.O_TMPFILE | os.O_EXCL | os.O_RDWR, 0o600, dir_fd=root)
    try:
        os.setxattr(fd, _ATTRIBUTE, secrets.token_bytes(32), os.XATTR_CREATE)
        os.fsync(fd)
        yield fd
    finally:
        os.close(fd)
        closed()


def require_empty(root: int, name: str) -> None:
    """Refuse an occupied slot without modifying the entry.

    Raises
    ------
    ImageMismatchError
        For example, an old named archive remains after interruption.
    """
    try:
        os.stat(name, dir_fd=root, follow_symlinks=False)
    except FileNotFoundError:
        return
    msg = "Archive path occupied"
    raise ImageMismatchError(msg)
