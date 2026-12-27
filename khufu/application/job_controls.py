"""Coordinate execution and observation against existing durable job history.

The observer never reserves the environment. The verified worker owns the
mutation lock for its whole effect window and rechecks its durable identity
after waiting, before handing control to the operation.
"""

import contextlib
import math
import time
import typing as typ

from khufu.application.jobs import recover
from khufu.domain.jobs import State, TransitionError
from khufu.domain.ledger import Job

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.ledger import Digest
    from khufu.domain.supervision import Worker
    from khufu.ports.ledger import LedgerReader
    from khufu.ports.mutation_lock import MutationLocks
    from khufu.ports.supervision import ControlStore


def observe(
    store: LedgerReader, job: Digest, *, wait: float | None = None
) -> State | None:
    """Observe without changing the job, for example observe(store, job, wait=2).

    Returns
    -------
    State | None
        Current state for plain reads, or a settled state on a timed wait.
        None indicates only expiration of the observer's deadline.

    Raises
    ------
    ValueError
        If the caller supplies an invalid observation period.
    """
    if wait is None:
        return recover(store, job).state
    if not math.isfinite(wait) or wait < 0:
        message = "invalid observer timeout"
        raise ValueError(message)
    deadline = time.monotonic() + wait
    while True:
        state = recover(store, job).state
        if state not in {State.QUEUED, State.RUNNING, State.RECONCILING}:
            return state
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        time.sleep(min(remaining, 0.1))


def _running_job(store: ControlStore, identity: Digest) -> Job:
    """Load an authorized job inside the mutation transaction.

    Returns
    -------
    Job
        The current job, for example _running_job(store, owner.attempt.job).

    Raises
    ------
    TransitionError
        If the job disappeared or left the running state.
    """
    job = store.lookup(Job, identity)
    if job is None or recover(store, identity).state is not State.RUNNING:
        raise TransitionError
    return job


def _verified(store: ControlStore, owner: Worker) -> Job:
    """Check the durable attempt, for example _verified(store, worker).

    Returns
    -------
    Job
        Persisted job including the authenticated environment.

    Raises
    ------
    TransitionError
        If a stale or unverified caller tries to run an effect.
    """
    identity = owner.attempt.job
    with store.transaction():
        if not owner.invocation or store.worker(identity) != owner:
            raise TransitionError
        if store.cancelling(identity):
            raise TransitionError
        return _running_job(store, identity)


@contextlib.contextmanager
def mutation(
    store: ControlStore,
    locks: MutationLocks,
    owner: Worker,
    *,
    timeout: float,
) -> cabc.Generator[Job]:
    """Protect an effect window, for example mutation(db, locks, owner, timeout=1).

    Yields
    ------
    Job
        The verified job while the worker holds its exclusive lock.

    Raises
    ------
    TransitionError
        If the job changed while waiting for the lock.
    """
    if owner.stop or owner.denied:
        raise TransitionError
    job = _verified(store, owner)
    with locks.hold(job.environment, timeout):
        if _verified(store, owner) != job:
            raise TransitionError
        yield job
