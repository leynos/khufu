"""Controlled failure at the profile publication boundary."""

import os
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest


def refuse_directory_sync(patch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Fail only the private directory flush, leaving regular writes intact."""
    sync = os.fsync

    def fail_directory(fd: int) -> None:
        """Fail only after replacing the file.

        Raises
        ------
        OSError
            Failed directory sync.
        """
        if os.path.samestat((tmp_path / "khufu").stat(), os.fstat(fd)):
            raise OSError
        sync(fd)

    patch.setattr(os, "fsync", fail_directory)
