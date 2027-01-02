"""Coordinate durable job transitions without executing external effects."""

import typing as typ

from khufu.domain import jobs as j
from khufu.domain.job_transitions import replay, transition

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


def advance(store: Ledger, job: Digest, change: j.Change) -> j.Run:
    """Commit a change before returning, for example advance(store, job, intent).

    Call recover inside the reserved writer transaction to validate the
    transition against committed history before persisting the change. The
    store repeats that check, because the event insert must not run for an
    illegal change and the writer port must be safe without this service.

    Returns
    -------
    j.Run
        State a subsequent reader can recover by job identity.
    """
    with store.transaction():
        updated = transition(recover(store, job), change)
        event = None
        if isinstance(change, j.Intent | j.Observation):
            row = j.effect_event(job, change)
            store.insert(row)
            event = row.event
        store.record(job, change, event)
    return updated
