"""Pin private Linux directories and publish their files atomically."""

import contextlib
import os
import stat
import typing as typ
from pathlib import Path

from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW
_PRIVATE_DIR = 0o700
_PRIVATE_FILE = 0o600


def check(info: os.stat_result, mode: int) -> None:
    """Check the opened object rather than trusting its name.

    Raises
    ------
    UnsafeStorageError
        The owner or mode is unsafe.
    """
    actual = (info.st_uid, stat.S_IMODE(info.st_mode))
    if actual != (os.geteuid(), mode):
        raise UnsafeStorageError


def _child(parent: int, name: str, *, create: bool) -> int:
    """Open one directory component without following symlinks.

    Returns
    -------
    int
        Owned directory descriptor.
    """
    if create:
        with contextlib.suppress(FileNotFoundError):
            return os.open(name, _DIRECTORY, dir_fd=parent)
        with contextlib.suppress(FileExistsError):
            os.mkdir(name, _PRIVATE_DIR, dir_fd=parent)
    return os.open(name, _DIRECTORY, dir_fd=parent)


@contextlib.contextmanager
def directory(root: Path, *, create: bool) -> cabc.Generator[int]:
    """Pin each component during traversal.

    Yields
    ------
    int
        The verified private directory.

    Raises
    ------
    UnsafeStorageError
        An unsafe component or root was supplied.
    """
    if not root.is_absolute() or ".." in root.parts:
        raise UnsafeStorageError
    with contextlib.ExitStack() as stack:
        try:
            fd = os.open("/", _DIRECTORY)
            stack.callback(os.close, fd)
            for name in root.parts[1:]:
                fd = _child(fd, name, create=create)
                stack.callback(os.close, fd)
        except NotADirectoryError:
            raise UnsafeStorageError from None
        check(os.fstat(fd), _PRIVATE_DIR)
        yield fd


def _same(directory: int, name: str, identity: os.stat_result) -> bool:
    """Compare an owned temporary file with its current directory entry.

    Returns
    -------
    bool
        True only if the original inode is still present.
    """
    try:
        current = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return os.path.samestat(current, identity)


def replace(directory: int, raw: bytes, name: str, target: str) -> None:
    """Publish a flushed file before acknowledging directory durability.

    Raises
    ------
    UnsafeStorageError
        The temporary name was replaced before publication.
    IndeterminateWriteError
        The new file is visible but the directory sync failed.
    """
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    fd = os.open(name, flags, _PRIVATE_FILE, dir_fd=directory)
    identity = None
    published = False
    try:
        identity = os.fstat(fd)
        os.fchmod(fd, _PRIVATE_FILE)
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
        if not _same(directory, name, identity):
            raise UnsafeStorageError
        os.replace(name, target, src_dir_fd=directory, dst_dir_fd=directory)
        published = True
    finally:
        try:
            if not published:
                # Linux exposes the still-open inode through procfs even if
                # fstat failed. Never guess from the staging name alone.
                pinned = (
                    identity
                    if identity is not None
                    else Path(f"/proc/self/fd/{fd}").stat()
                )
                if _same(directory, name, pinned):
                    os.unlink(name, dir_fd=directory)
        finally:
            os.close(fd)
    try:
        os.fsync(directory)
    except OSError as exc:
        raise IndeterminateWriteError from exc


def check_file(info: os.stat_result) -> None:
    """Require one link to a private regular file, such as a saved profile.

    Raises
    ------
    UnsafeStorageError
        The opened or observed entry has unsafe ownership, mode or type.
    """
    check(info, _PRIVATE_FILE)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise UnsafeStorageError
