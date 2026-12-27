"""Coordinate durable job transitions without executing external effects."""

import functools
import typing as typ

from khufu.domain import jobs as j
from khufu.domain.job_transitions import transition
from khufu.domain.ledger import Digest, Event, EventKind

if typ.TYPE_CHECKING:
    from khufu.ports.ledger import Ledger


def recover(store: Ledger, job: Digest) -> j.Run:
    """Replay one job, for example recover(store, job.job).

    Returns
    -------
    j.Run
        Projection of exactly the committed history.
    """
    return functools.reduce(transition, store.history(job), j.Run())


def advance(store: Ledger, job: Digest, change: j.Change) -> j.Run:
    """Commit a change before returning, for example advance(store, job, intent).

    Returns
    -------
    j.Run
        State a subsequent reader can recover by job identity.
    """
    with store.transaction():
        updated = transition(recover(store, job), change)
        event = None
        if isinstance(change, j.Intent | j.Observation):
            kind = (
                EventKind.INTENT if isinstance(change, j.Intent) else EventKind.OUTCOME
            )
            event = Digest.of(
                job.value + change.step.value + change.attempt.value + bytes([kind])
            )
            store.insert(Event(event, change.step, kind))
        store.record(job, change, event)
    return updated
