"""Failure paths at the host profile storage transaction boundary."""

import os
import typing as typ

import pytest

from khufu.adapters import profiles as storage
from khufu.adapters.profiles import FileProfiles
from khufu.domain.profiles import MissingProfileError

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("create", "expected"),
    [(True, FileNotFoundError), (False, MissingProfileError)],
)
def test_missing_storage_component(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    create: bool,
    expected: type[Exception],
) -> None:
    """Keep create and edit failures distinct when the profile root is absent."""
    original_mkdir = os.mkdir

    def disappear(name: str, mode: int = 0o777, *, dir_fd: int | None = None) -> None:
        """Fail creation at the private directory component.

        Raises
        ------
        FileNotFoundError
            The private directory vanished before it could be opened.
        """
        if create and name == "khufu":
            raise FileNotFoundError
        original_mkdir(name, mode, dir_fd=dir_fd)

    monkeypatch.setattr(storage.os, "mkdir", disappear)
    with pytest.raises(expected):
        FileProfiles(tmp_path).change(lambda records: None, create=create)
