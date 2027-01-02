"""Failure paths at the host profile storage transaction boundary.

Inject failures at FileProfiles directory and staging boundaries to
check descriptor cleanup and preservation of entries owned by others.
"""

import errno
import os
import stat
import typing as typ

import pytest

from khufu.adapters import profiles as storage
from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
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
                storage._replace(directory, b"candidate", bytes(16))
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


@pytest.mark.parametrize("defect", ["mode", "owner"])
@pytest.mark.parametrize("operation", ["read", "write"])
def test_private_directory_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: str, operation: str
) -> None:
    """Reject the directory independently of a valid, private snapshot."""
    store = FileProfiles(tmp_path)
    profiles = Profiles(store)
    profiles.create("episodic", {"cpu": 2})
    baseline = {"episodic": {"cpu": 2}}
    assert store.read() == baseline, "Invalid starting snapshot"
    private = tmp_path / "khufu"
    snapshot = private / "profiles.json"
    previous = snapshot.read_bytes()
    identity = private.stat()
    original = os.fstat

    def foreign_owner(fd: int) -> os.stat_result:
        """Substitute a foreign owner only for the pinned directory.

        Returns
        -------
        os.stat_result
            Unchanged metadata for every other inode.
        """
        info = original(fd)
        if not os.path.samestat(info, identity):
            return info
        fields = list(info)
        fields[stat.ST_UID] = info.st_uid + 1
        return os.stat_result(fields)

    def publish() -> None:
        """Attempt a distinct, valid change to the collection."""
        profiles.create("ghillie", {})

    try:
        with monkeypatch.context() as patch:
            if defect == "mode":
                private.chmod(0o755)
            else:
                patch.setattr(storage.os, "fstat", foreign_owner)
            attempt = store.read if operation == "read" else publish
            with pytest.raises(storage.UnsafeStorageError):
                attempt()
            assert snapshot.read_bytes() == previous, "Refusal changed the file"
    finally:
        private.chmod(stat.S_IMODE(identity.st_mode))
    assert store.read() == baseline, "Restoring the directory lost the profile"
    publish()
    assert snapshot.read_bytes() != previous, "Control edit did not change the file"
    assert store.read() == {**baseline, "ghillie": {}}, "Control edit lost"


@pytest.mark.parametrize("mask", [0o077, 0o200, 0o777])
def test_update_ignores_umask(tmp_path: Path, mask: int) -> None:
    """An update must leave a snapshot that later reads accept."""
    store = FileProfiles(tmp_path)
    store.change(lambda records: records.update(episodic={"cpu": 2}))
    previous = os.umask(mask)
    try:
        store.change(lambda records: records.update(episodic={"cpu": 5}))
    finally:
        os.umask(previous)
    assert store.read() == {"episodic": {"cpu": 5}}, "Update became unreadable"
