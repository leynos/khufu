"""Store immutable feedback files beneath a pinned private state directory."""

import dataclasses as dc
import fcntl
import os
import secrets
import typing as typ

from khufu.adapters import private_files
from khufu.domain.feedback import MAX_RECORD, valid_id
from khufu.ports.profiles import UnsafeStorageError

if typ.TYPE_CHECKING:
    from pathlib import Path


@dc.dataclass(frozen=True, slots=True)
class Notes:
    """Use one owner-only file per note and serialize cooperating writers."""

    root: Path

    def add(self, payload: bytes) -> str:
        """Publish already sanitized bytes under a fresh identifier.

        Returns
        -------
        str
            A generated public feedback identifier.

        Raises
        ------
        FileExistsError
            A collision would overwrite another entry.
        """
        name = f"feedback_{secrets.token_hex(16)}"
        with private_files.directory(self.root, create=True) as directory:
            fcntl.flock(directory, fcntl.LOCK_EX)
            try:
                os.stat(name, dir_fd=directory, follow_symlinks=False)
            except FileNotFoundError:
                staging = f".note-{secrets.token_hex(16)}"
                private_files.replace(directory, payload, staging, name)
                return name
            raise FileExistsError

    def get(self, name: str) -> bytes:
        """Read a bounded private regular file, for example one stored note.

        Returns
        -------
        bytes
            Encoded record for validation by the application.

        Raises
        ------
        UnsafeStorageError
            Unsafe identity, link, mode or record size.
        """
        if not valid_id(name):
            raise UnsafeStorageError
        with private_files.directory(self.root, create=False) as directory:
            return _read_note(directory, name)

    def names(self) -> tuple[str, ...]:
        """Enumerate published names under a shared lock.

        Returns
        -------
        tuple
            Sorted identities, excluding temporary files.
        """
        try:
            with private_files.directory(self.root, create=False) as directory:
                fcntl.flock(directory, fcntl.LOCK_SH)
                with os.scandir(directory) as entries:
                    return tuple(
                        sorted(
                            entry.name
                            for entry in entries
                            if valid_id(entry.name)
                            and entry.is_file(follow_symlinks=False)
                        )
                    )
        except FileNotFoundError:
            return ()


def _read_note(directory: int, name: str) -> bytes:
    """Pin a private record before reading a bounded payload.

    Returns
    -------
    bytes
        One encoded feedback note.

    Raises
    ------
    UnsafeStorageError
        A concurrent replacement or oversize note prevents safe display.
    """
    info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    private_files.check_file(info)
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
    fd = os.open(name, flags, dir_fd=directory)
    try:
        current = os.fstat(fd)
        private_files.check_file(current)
        if not os.path.samestat(info, current):
            raise UnsafeStorageError
        with os.fdopen(fd, "rb", closefd=False) as stream:
            data = stream.read(MAX_RECORD + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_RECORD:
        raise UnsafeStorageError
    return data
