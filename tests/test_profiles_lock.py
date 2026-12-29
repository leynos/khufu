"""Observe contention on the host profile directory using real Linux locks.

Exercise FileProfiles under lock contention to verify that competing
edits serialize through the same directory lock.
"""

import fcntl
import os
import threading
import typing as typ
from concurrent.futures import ThreadPoolExecutor

import pytest

from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_directory_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A second writer must contend on the pinned directory before editing."""
    profiles = Profiles(FileProfiles(tmp_path))
    profiles.create("existing", {})
    flock = fcntl.flock
    blocked = threading.Event()

    def observe(fd: int, mode: int) -> None:
        """Prove contention before allowing the blocking call to proceed."""
        with pytest.raises(BlockingIOError):
            flock(fd, mode | fcntl.LOCK_NB)
        blocked.set()
        flock(fd, mode)

    monkeypatch.setattr(fcntl, "flock", observe)
    held = os.open(tmp_path / "khufu", os.O_DIRECTORY)
    with ThreadPoolExecutor(max_workers=1) as pool:
        try:
            flock(held, fcntl.LOCK_EX)
            writer = pool.submit(profiles.create, "second", {})
            assert blocked.wait(5), "No contention on the directory"
            assert not writer.done(), "Writer bypassed the held lock"
        finally:
            os.close(held)
        writer.result(timeout=5)
    assert profiles.names() == ("existing", "second"), "Locked edit lost"
