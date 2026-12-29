"""Internal installed service and ExecStopPost composition root."""

import os
import sys
import time
import uuid
from pathlib import Path

from khufu.adapters.commands.supervision import START_SECONDS, UserServices
from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.job_controls import mutation
from khufu.application.supervision import claim, finalize
from khufu.domain.jobs import TransitionError
from khufu.domain.supervision import Attempt, Stop, Worker
from khufu.ports.mutation_lock import LockBusyError


def enter() -> bool:
    """Persist verified ownership before work, for example enter().

    Returns
    -------
    bool
        True only after a committed claim or verified finalization.
    """
    action, path, digest, number = sys.argv[1:]
    attempt = Attempt(restore_digest(bytes.fromhex(digest)), int(number))
    directory = Path(path)
    identity = os.environ.get("INVOCATION_ID", "")
    if (
        not Path("/proc/self/cgroup")
        .read_text(encoding="utf-8")
        .strip()
        .endswith("/" + attempt.unit)
    ):
        return False
    with ledger(directory) as store:
        if action == "finalize":
            stop = Stop(
                os.getenv("SERVICE_RESULT"), os.getenv("EXIT_STATUS"), uuid.uuid4().hex
            )
            return finalize(store, attempt, identity, stop)
        # Type=exec can start Python before the launcher has committed the receipt.
        deadline = time.monotonic() + START_SECONDS + 1
        while not getattr(store.worker(attempt.job), "invocation", None):
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
        seen = UserServices(directory).inspect(attempt)
        return action == "run" and claim(store, attempt, identity, seen)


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
