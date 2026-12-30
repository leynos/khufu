"""Write explicitly selected report files under existing private directories."""

import os
import secrets
import stat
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
        try:
            info = os.stat(path.name, dir_fd=directory, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            private_files.check(info, 0o600)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise UnsafeStorageError
        name = f".report-{secrets.token_hex(16)}"
        private_files.replace(directory, payload, name, path.name)
