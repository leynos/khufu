"""Failure paths at the host profile storage transaction boundary.

Inject failures at FileProfiles directory and staging boundaries to
check descriptor cleanup and preservation of entries owned by others.
"""

import errno
import os
import typing as typ

import pytest

from khufu.adapters import private_files as storage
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


@pytest.mark.parametrize("operation", ["fstat", "fdopen"])
@pytest.mark.parametrize("replace", [False, True])
def test_staging_setup_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, operation: str, *, replace: bool
) -> None:
    """Close the new descriptor and remove only the original staging inode."""
    directory = os.open(tmp_path, os.O_DIRECTORY | os.O_RDONLY)
    staged = tmp_path / (".profiles-" + "00" * 16)
    published = tmp_path / "profiles.json"
    published.write_bytes(b"previous")
    descriptors: list[int] = []
    real_stat = os.fstat

    def fail(fd: int, *_args: object, **_kwargs: object) -> None:
        """Replace the entry while the descriptor still pins its original inode.

        Raises
        ------
        OSError
            Failed staging setup.
        """
        descriptors.append(fd)
        if replace:
            staged.unlink()
            staged.write_bytes(b"other")
        msg = "setup"
        raise OSError(msg)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(storage.os, operation, fail)
            with pytest.raises(OSError, match="setup"):
                storage.replace(directory, b"candidate", staged.name, published.name)
        (fd,) = descriptors
        with pytest.raises(OSError, check=lambda exc: exc.errno == errno.EBADF):
            real_stat(fd)
        assert published.read_bytes() == b"previous", "Setup published a failed edit"
        if replace:
            assert staged.read_bytes() == b"other", "Removed another writer's entry"
        else:
            assert not staged.exists(), "Owned staging file survived setup failure"
    finally:
        os.close(directory)


@pytest.mark.parametrize("kind", ["existing", "winner", "symlink"])
def test_directory_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    """Open existing parents directly and verify the winner of a creation race."""
    original = os.mkdir
    root = tmp_path / "khufu"
    if kind == "existing":
        root.mkdir(mode=0o700)

    def race(name: str, mode: int, *, dir_fd: int) -> None:
        """Install the competing entry immediately before the real mkdir."""
        assert name == "khufu", "Tried to create an existing parent"
        assert kind != "existing", "Redundant mkdir"
        if kind == "symlink":
            root.symlink_to(tmp_path)
        else:
            original(name, mode, dir_fd=dir_fd)
        original(name, mode, dir_fd=dir_fd)

    monkeypatch.setattr(storage.os, "mkdir", race)
    store = FileProfiles(tmp_path)
    if kind == "symlink":
        with pytest.raises(storage.UnsafeStorageError):
            store.change(lambda records: None)
        assert not (tmp_path / "profiles.json").exists(), "Followed symlink"
    else:
        store.change(lambda records: None)
        assert (root / "profiles.json").is_file(), "Lost edit"
        assert store.read() == {}, "Unexpected profiles"
