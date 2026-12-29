"""Compose the internal installed worker and its ExecStopPost finalizer.

The process edge supplies cgroup evidence, the private ledger and user manager.
An accepted claim is not a successful application operation.
"""

import os
import sys
import time
import typing as typ
import uuid
from pathlib import Path

from khufu.adapters.commands.service_argv import unit_name
from khufu.adapters.commands.supervision import (
    START_SECONDS,
    UserServices,
    service_stop,
)
from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.job_controls import mutation
from khufu.application.supervision import claim, finalize
from khufu.domain.jobs import TransitionError
from khufu.domain.ledger import LedgerError
from khufu.domain.supervision import Attempt, Worker, valid_invocation
from khufu.ports.mutation_lock import LockBusyError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.ports.supervision import Supervisor, WorkerStore


def _cgroup() -> str:
    """Read the process membership at the point of admission.

    Returns
    -------
    str
        The unmodified kernel report, for example a unified hierarchy entry.
    """
    return Path("/proc/self/cgroup").read_text(encoding="utf-8")


def _event_id() -> str:
    """Allocate an identity for this finalizer invocation only.

    Returns
    -------
    str
        A fresh hexadecimal UUID without separators.
    """
    return uuid.uuid4().hex


def _receipt_ready(
    store: WorkerStore,
    attempt: Attempt,
    clock: cabc.Callable[[], float],
    pause: cabc.Callable[[float], None],
) -> bool:
    """Wait for a launcher without holding a ledger reservation.

    Returns
    -------
    bool
        False at the receipt deadline.
    """
    # Type=exec can start Python before the launcher has committed the receipt.
    deadline = clock() + START_SECONDS + 1
    while not getattr(store.worker(attempt.job), "invocation", None):
        if clock() >= deadline:
            return False
        pause(0.05)
    return True


def run_claim(
    store: WorkerStore,
    host: Supervisor,
    attempt: Attempt,
    identity: str,
) -> bool:
    """Wait for the independent launch receipt before requesting ownership.

    Returns
    -------
    bool
        False if, for example, the launcher never commits its receipt.
    """
    if not _receipt_ready(store, attempt, time.monotonic, time.sleep):
        return False
    seen = host.inspect(attempt)
    return claim(store, attempt, identity, seen)


def record_stop(
    store: WorkerStore,
    attempt: Attempt,
    identity: str,
    environment: cabc.Mapping[str, str],
) -> bool:
    """Bind the finalizer evidence to the exact worker and stop event.

    Returns
    -------
    bool
        True for an accepted stop, including an exact replay of that event.
    """
    stop = service_stop(
        environment.get("SERVICE_RESULT"), environment.get("EXIT_STATUS"), _event_id()
    )
    return finalize(store, attempt, identity, stop)


def enter() -> bool:
    """Persist verified ownership before work, for example enter().

    Returns
    -------
    bool
        True only after a committed claim or verified finalization.
    """
    try:
        action, path, digest, number = sys.argv[1:]
        attempt = Attempt(restore_digest(bytes.fromhex(digest)), int(number))
        if action not in {"run", "finalize"} or not _cgroup().strip().endswith(
            "/" + unit_name(attempt)
        ):
            return False
    except LedgerError, OSError, ValueError:
        return False
    directory = Path(path)
    identity = os.environ.get("INVOCATION_ID", "")
    if not valid_invocation(identity):
        return False
    with ledger(directory) as store:
        if action == "finalize":
            return record_stop(store, attempt, identity, os.environ)
        return run_claim(store, UserServices(directory), attempt, identity)


def main(*, timeout: float = 5.0) -> int:
    """Enter the verified mutation window, for example main(timeout=5).

    Returns
    -------
    int
        Zero for a durable finalizer, five for contention or seven when
        execution cannot proceed. No application operation is registered yet.
    """
    if not enter():
        return 7
    if sys.argv[1] == "finalize":
        return 0
    directory = Path(sys.argv[2])
    job = restore_digest(bytes.fromhex(sys.argv[3]))
    attempt = Attempt(job, int(sys.argv[4]))
    owner = Worker(attempt, os.environ["INVOCATION_ID"])
    locks = EnvironmentLocks(directory)
    try:
        with ledger(directory) as store, mutation(store, locks, owner, timeout=timeout):
            # Later application operations must run inside this boundary.
            return 7
    except LockBusyError:
        return 5
    except TransitionError:
        return 7


if __name__ == "__main__":
    sys.exit(main())
