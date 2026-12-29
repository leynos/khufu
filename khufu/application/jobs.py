"""Coordinate durable job transitions without executing external effects."""

import functools
import typing as typ

from khufu.domain import jobs as j
from khufu.domain.job_transitions import transition

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.ports.ledger import Ledger, LedgerReader


def recover(store: LedgerReader, job: Digest) -> j.Run:
    """Replay one job, for example recover(store, job.job).

    Returns
    -------
    j.Run
        Projection of exactly the committed history.

    Raises (from LedgerReader.history)
    ----------------------------------
    LedgerError
        If the job is unknown or has unclassified legacy evidence.
    """
    return replay(store.history(job))


def replay(history: tuple[j.Change, ...]) -> j.Run:
    """Apply the shared transition relation to a single captured history.

    Returns
    -------
    j.Run
        The projected state, for example replay(()).state is State.QUEUED.
    """
    return functools.reduce(transition, history, j.Run())


def advance(store: Ledger, job: Digest, change: j.Change) -> j.Run:
    """Commit a change before returning, for example advance(store, job, intent).

    Call recover inside the reserved writer transaction to validate the
    transition against committed history before persisting the change.

    Returns
    -------
    j.Run
        State a subsequent reader can recover by job identity.
    """
    with store.transaction():
        return record_change(store, job, recover(store, job), change)


def record_change(store: Ledger, job: Digest, run: j.Run, change: j.Change) -> j.Run:
    """Apply one change within the caller's reserved writer transaction.

    Returns
    -------
    j.Run
        The new projection, for example record_change(db, job, prior, result).
    """
    updated = transition(run, change)
    event = None
    if isinstance(change, j.Intent | j.Observation):
        row = j.effect_event(job, change)
        store.insert(row)
        event = row.event
    store.record(job, change, event)
    return updated
