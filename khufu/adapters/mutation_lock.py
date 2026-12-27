"""Serialize Linux workers on stable inodes under the private ledger root.

Each holder opens its own description. Never unlink the inode on release,
because another waiter may already reference it. Child executables do not
inherit the descriptor.
"""

import contextlib
import dataclasses as dc
import fcntl
import math
import os
import stat
import time
import typing as typ

from khufu.adapters.ledger_location import verify_directory
from khufu.domain.ledger import LedgerError
from khufu.ports.mutation_lock import LockBusyError

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.ledger import Digest


def _reserve(fd: int, deadline: float) -> None:
    """Poll without an unbounded kernel wait, for example _reserve(fd, end).

    Raises
    ------
    LockBusyError
        If another process still holds the environment at expiry.
    """
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LockBusyError from None
            time.sleep(min(remaining, 0.05))
        else:
            return


def _verify(fd: int, path: Path) -> None:
    """Reject linked or substituted objects, for example _verify(fd, path).

    Raises
    ------
    LedgerError
        If the descriptor lacks an exclusive private name.
    """
    meta = os.fstat(fd)
    expected = (stat.S_IFREG | 0o600, os.getuid(), 1)
    actual = (meta.st_mode, meta.st_uid, meta.st_nlink)
    if actual != expected or not os.path.samestat(meta, path.lstat()):
        message = "unsafe environment lock"
        raise LedgerError(message)


@dc.dataclass(frozen=True, slots=True)
class EnvironmentLocks:
    """Use one private ledger root, for example EnvironmentLocks(state)."""

    directory: Path

    @contextlib.contextmanager
    def hold(self, environment: Digest, timeout: float) -> cabc.Generator[None]:
        """Reserve the environment, for example with locks.hold(owner, 5).

        Yields
        ------
        None
            The caller may now revalidate and perform state-sensitive work.

        Raises
        ------
        ValueError
            For an invalid deadline.
        LedgerError
            If the host cannot safely provide the lock.
        """
        if not math.isfinite(timeout) or timeout < 0:
            message = "invalid lock timeout"
            raise ValueError(message)
        deadline = time.monotonic() + timeout
        path = self.directory / f"mutation-{environment.value.hex()}.lock"
        flags = os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK
        with contextlib.ExitStack() as stack:
            try:
                verify_directory(self.directory)
                fd = os.open(path, flags, 0o600)
                stack.callback(os.close, fd)
                _verify(fd, path)
                _reserve(fd, deadline)
                _verify(fd, path)
            except OSError:
                message = "environment lock unavailable"
                raise LedgerError(message) from None
            yield
