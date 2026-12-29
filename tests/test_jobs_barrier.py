"""Finite installed-wheel worker for the observer qualification.

Runs through the installed entry, verified mutation boundary and real ledger.
Only the barrier represents an application effect. It never deploys anything.
"""

import sys
from pathlib import Path

from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.job_controls import mutation
from khufu.application.jobs import advance
from khufu.domain.jobs import State
from khufu.worker import enter
from tests.test_supervision_barrier import wait_for_release


def run() -> None:
    """Hold an authenticated mutation until both observers have exited."""
    assert enter(), "Claim failed"
    directory = Path(sys.argv[2])
    job = restore_digest(bytes.fromhex(sys.argv[3]))
    with ledger(directory) as store:
        owner = store.worker(job)
        assert owner, "No committed attempt"
        with mutation(store, EnvironmentLocks(directory), owner, timeout=2):
            (directory / "ready").touch(exist_ok=False)
            wait_for_release(directory)
            advance(store, job, State.SUCCEEDED)


if __name__ == "__main__":
    run()
