"""Coordinate durable job transitions without executing external effects."""

import functools
import typing as typ

from khufu.domain import jobs as j
from khufu.domain.job_transitions import transition

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.ports.ledger import Ledger, LedgerReader
    from khufu.ports.supervision import JobObserver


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
    return functools.reduce(transition, store.history(job), j.Run())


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


def activity(reader: JobObserver) -> tuple[str, ...]:
    """Project a bounded job window using committed transitions only.

    Returns
    -------
    tuple[str, ...]
        For example, a queued submission contains its digest and queued state.
    """
    limit = 20
    _, identities = reader.job_page(b"", None, limit + 1)
    lines: list[str] = []
    for identity in identities[:limit]:
        run = recover(reader, identity)
        lines.append(f"job_{identity.value.hex()} {run.state.value}")
        for attempt in run.attempts[-limit:]:
            detail = f"{attempt.intent.effect.name} {attempt.phase.value}"
            if attempt.outcome:
                detail += f" {attempt.outcome.result.name}"
                lines.extend((
                    detail,
                    f"  evidence {attempt.outcome.evidence.value.hex()}",
                ))
            else:
                lines.append(detail)
    if len(identities) > limit:
        lines.append("More jobs available via jobs list.")
    return tuple(lines)
