"""Write explicitly selected report files under existing private directories."""

import os
import secrets
from pathlib import Path

from khufu.adapters import private_files
from khufu.ports.profiles import UnsafeStorageError


def publish(destination: str, payload: bytes) -> None:
    """Replace a private regular file or create a new report.

    Raises
    ------
    UnsafeStorageError
        The destination is unsafe, for example a symbolic link.
    """
    if "\x00" in destination or destination.endswith(("/", "/.")):
        raise UnsafeStorageError
    path = Path(destination)
    if not path.name or ".." in path.parts:
        raise UnsafeStorageError
    with private_files.directory(path.absolute().parent, create=False) as directory:
        _check_destination(directory, path.name)
        name = f".report-{secrets.token_hex(16)}"
        private_files.replace(directory, payload, name, path.name)


def _check_destination(directory: int, name: str) -> None:
    """Permit a new file or replacement of a private regular file.

    Shared file validation rejects unsafe entries such as hard links.
    """
    try:
        info = os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return
    private_files.check_file(info)
