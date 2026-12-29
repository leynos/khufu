"""Verify publication order and recovery for nested configuration roots."""

import os
import typing as typ

import pytest

from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.ports.profiles import IndeterminateWriteError
from tests.profile_failures import refuse_directory_sync

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("level", [0, 1, 2])
def test_parent_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, level: int
) -> None:
    """Fail each new link, then retry after the directory has become visible."""
    root = tmp_path / "home" / "config"
    private = root / "khufu"
    snapshot = private / "profiles.json"
    child = (root.parent, root, private)[level]
    sync = os.fsync
    synced: list[os.stat_result] = []
    fault = OSError("parent sync failed")

    def record(fd: int) -> None:
        """Track the open inode through the final rename."""
        synced.append(os.fstat(fd))
        sync(fd)

    def refuse(fd: int) -> None:
        """Refuse only the parent of the selected directory entry."""
        if child.parent.exists() and os.path.samestat(
            os.fstat(fd), child.parent.stat()
        ):
            raise fault
        sync(fd)

    profiles = Profiles(FileProfiles(root))
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", refuse)
        with pytest.raises(OSError, match="parent sync failed") as caught:
            profiles.create("episodic", {"cpu": 2})
    assert caught.value is fault, "Parent failure misclassified"
    assert child.is_dir(), "Parent synced before the child was linked"
    assert not snapshot.exists(), "Published before parent sync succeeded"

    monkeypatch.setattr(os, "fsync", record)
    profiles.create("episodic", {"cpu": 2})
    expected = (*reversed(private.parents), snapshot, private)
    assert len(synced) == len(expected), "Wrong number of flushes on retry"
    for info, path in zip(synced, expected, strict=True):
        assert os.path.samestat(info, path.stat()), f"Expected flush of {path}"
    synced.clear()
    assert FileProfiles(root).read() == {"episodic": {"cpu": 2}}, "Retry lost"
    assert not synced, "Read flushed storage"


def test_first_replacement_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Failure after publication requires inspection even on first creation."""
    root = tmp_path / "home" / "config"
    with monkeypatch.context() as patch:
        refuse_directory_sync(patch, root)
        with pytest.raises(IndeterminateWriteError):
            Profiles(FileProfiles(root)).create("ghillie", {})
    assert FileProfiles(root).read() == {"ghillie": {}}, "Replacement lost"
