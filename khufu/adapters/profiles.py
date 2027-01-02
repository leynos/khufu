"""Private, bounded host profiles for Linux local filesystems.

FileProfiles implements the ProfileStore port. A failed directory sync after
replacement leaves the outcome uncertain. Read the record before retrying.
"""

import contextlib
import dataclasses as dc
import errno
import fcntl
import json
import os
import secrets
import stat
import typing as typ
from pathlib import Path

from khufu.adapters import profile_codec
from khufu.domain.profiles import MissingProfileError
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain import profiles as model
    from khufu.ports.profiles import Change

_LIMIT = 256 * 1024
_FILE = "profiles.json"
_DIRECTORY = os.O_DIRECTORY | os.O_NOFOLLOW
_PRIVATE_DIR = 0o700
_PRIVATE_FILE = 0o600


def _check(info: os.stat_result, mode: int) -> None:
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
def _directory(root: Path, *, create: bool) -> cabc.Generator[int]:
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
            for name in (*root.parts[1:], "khufu"):
                parent = fd
                fd = _child(fd, name, create=create)
                stack.callback(os.close, fd)
                # An existing entry may belong to a racing or failed initializer.
                if create:
                    os.fsync(parent)
        except NotADirectoryError:
            raise UnsafeStorageError from None
        _check(os.fstat(fd), _PRIVATE_DIR)
        yield fd


def _open_snapshot(directory: int) -> int:
    """Open the current file without following links or waiting on a pipe.

    Returns
    -------
    int
        An owned descriptor requiring validation before any reads.

    Raises
    ------
    UnsafeStorageError
        A symlink was encountered.
    OSError
        The snapshot is missing or inaccessible.
    """
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        return os.open(_FILE, flags, dir_fd=directory)
    except OSError as exc:
        if exc.errno == errno.ELOOP:
            raise UnsafeStorageError from None
        raise


def _read(directory: int) -> model.Records:
    """Read a single bounded snapshot, including a one-byte overflow probe.

    Returns
    -------
    model.Records
        Empty on first use.

    Raises
    ------
    UnsafeStorageError
        The profile document is unsafe or oversized.
    """
    try:
        fd = _open_snapshot(directory)
    except FileNotFoundError:
        return {}
    try:
        info = os.fstat(fd)
        _check(info, _PRIVATE_FILE)
        kind_and_links = (stat.S_IFMT(info.st_mode), info.st_nlink)
        if kind_and_links != (stat.S_IFREG, 1):
            raise UnsafeStorageError
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(_LIMIT + 1)
    finally:
        os.close(fd)
    if len(raw) > _LIMIT:
        raise UnsafeStorageError
    return profile_codec.decode(raw)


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


def _replace(directory: int, raw: bytes, nonce: bytes) -> None:
    """Publish a flushed file before acknowledging directory durability.

    Raises
    ------
    UnsafeStorageError
        The temporary name was replaced before publication.
    IndeterminateWriteError
        The new file is visible but the directory sync failed.
    """
    name = f".profiles-{nonce.hex()}"
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    fd = os.open(name, flags, _PRIVATE_FILE, dir_fd=directory)
    identity = None
    published = False
    try:
        identity = os.fstat(fd)
        # The umask can remove owner access that later reads require.
        os.fchmod(fd, _PRIVATE_FILE)
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(fd)
        if not _same(directory, name, identity):
            raise UnsafeStorageError
        os.replace(name, _FILE, src_dir_fd=directory, dst_dir_fd=directory)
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


@contextlib.contextmanager
def _writer(root: Path, *, create: bool) -> cabc.Generator[int]:
    """Acquire the writer lock without initializing storage for existing edits.

    Yields
    ------
    int
        The exclusively locked directory.

    Raises
    ------
    MissingProfileError
        An existing profile was requested on an uninitialized host.
    FileNotFoundError
        A component disappeared during creation.
    """
    with contextlib.ExitStack() as stack:
        try:
            directory = stack.enter_context(_directory(root, create=create))
        except FileNotFoundError:
            if create:
                raise
            raise MissingProfileError from None
        fcntl.flock(directory, fcntl.LOCK_EX)
        yield directory


def _encode(records: model.Records) -> bytes:
    """Check that the next snapshot can be read back before publication.

    Returns
    -------
    bytes
        Canonical UTF-8 snapshot.

    Raises
    ------
    UnsafeStorageError
        The candidate exceeds the document size limit.
    """
    doc = {"version": 1, "profiles": records}
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    if len(raw) > _LIMIT:
        raise UnsafeStorageError
    profile_codec.decode(raw)
    return raw


@dc.dataclass(frozen=True, slots=True)
class FileProfiles:
    """A private collection beneath an XDG configuration root."""

    root: Path
    nonce: cabc.Callable[[int], bytes] = secrets.token_bytes

    def read(self) -> model.Records:
        """Read a snapshot without creating directories.

        Returns
        -------
        model.Records
            For example, an empty dictionary on a new host.
        """
        try:
            with _directory(self.root, create=False) as directory:
                return _read(directory)
        except FileNotFoundError:
            return {}

    def change(self, edit: Change, *, create: bool = True) -> None:
        """Serialize writers around a complete edit, e.g. a profile creation.

        UnsafeStorageError propagates for unsafe or oversized snapshots.
        """
        with _writer(self.root, create=create) as directory:
            records = _read(directory)
            edit(records)
            _replace(directory, _encode(records), self.nonce(16))
