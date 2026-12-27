"""Cross-process exclusion for independent validation workers."""

import multiprocessing as mp
import signal
import typing as typ

import pytest

from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.domain.ledger import Digest, LedgerError
from khufu.ports.mutation_lock import LockBusyError
from tests.rejected_effect import assert_rejected

if typ.TYPE_CHECKING:
    from multiprocessing.synchronize import Event
    from pathlib import Path


def _owner(path: Path, ready: Event) -> None:
    """Hold until killed by the parent after signalling ownership."""
    with EnvironmentLocks(path).hold(Digest(b"one"), 1):
        ready.set()
        signal.pause()


def test_worker_death(tmp_path: Path) -> None:
    """Kill only the owned child after it has entered the critical section."""
    locks = EnvironmentLocks(tmp_path)
    identity = Digest(b"one")
    context = mp.get_context("spawn")
    ready = context.Event()
    child = context.Process(target=_owner, args=(tmp_path, ready))
    child.start()
    try:
        assert ready.wait(10), "worker never acquired"
        with locks.hold(Digest(b"two"), 0), pytest.raises(LockBusyError):
            assert_rejected(locks.hold(identity, 0.02), "concurrent mutation")
    finally:
        child.kill()
        child.join(timeout=5)
    assert child.exitcode == -signal.SIGKILL, "wrong process exit"
    child.close()
    with locks.hold(identity, 0):
        assert len(tuple(tmp_path.iterdir())) == 2, "wrong lock scope"


def test_reopen_after_failure(tmp_path: Path) -> None:
    """An exception releases the lock without unlinking the coordination inode."""
    locks = EnvironmentLocks(tmp_path)
    identity = Digest(b"one")
    with pytest.raises(ValueError, match="invalid literal"), locks.hold(identity, 0):
        int("not-a-number")
    path = next(tmp_path.iterdir())
    before = path.stat()
    with locks.hold(identity, 0):
        assert path.stat().st_ino == before.st_ino, "lock replaced"
    path.chmod(0o644)
    with pytest.raises(LedgerError):
        assert_rejected(locks.hold(identity, 0), "public inode accepted")


@pytest.mark.parametrize("seconds", [-1, float("nan"), float("inf")])
def test_invalid_timeout(tmp_path: Path, seconds: float) -> None:
    """Invalid deadlines cannot touch storage."""
    with pytest.raises(ValueError, match="invalid lock timeout"):
        assert_rejected(
            EnvironmentLocks(tmp_path).hold(Digest(b"x"), seconds),
            "invalid deadline accepted",
        )
    assert not list(tmp_path.iterdir()), "unexpected lock"
