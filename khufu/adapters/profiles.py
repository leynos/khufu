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

from khufu.adapters import private_files, profile_codec
from khufu.domain.profiles import MissingProfileError
from khufu.ports.profiles import UnsafeStorageError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain import profiles as model
    from khufu.ports.profiles import Change

_LIMIT = 256 * 1024
_FILE = "profiles.json"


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
        private_files.check(info, 0o600)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise UnsafeStorageError
        with os.fdopen(fd, "rb", closefd=False) as stream:
            raw = stream.read(_LIMIT + 1)
    finally:
        os.close(fd)
    if len(raw) > _LIMIT:
        raise UnsafeStorageError
    return profile_codec.decode(raw)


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
            directory = stack.enter_context(
                private_files.directory(root / "khufu", create=create)
            )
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
            with private_files.directory(
                self.root / "khufu", create=False
            ) as directory:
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
            private_files.replace(
                directory, _encode(records), f".profiles-{self.nonce(16).hex()}", _FILE
            )
