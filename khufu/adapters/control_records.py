"""Transactional cancellation markers and retention of idempotency identities.

Use the current SQLite writer transaction. Deleting a completed job's
detail leaves its immutable identity and plan for safe replay. Shared content
and all infrastructure remain outside this adapter.
"""

import typing as typ

from khufu.adapters.ledger_schema import bind_digest
from khufu.domain.ledger import Digest, LedgerError

if typ.TYPE_CHECKING:
    import sqlite3

    from khufu.domain.ledger import Job


def register(db: sqlite3.Connection, job: Job) -> None:
    """Publish a new job in the same transaction as its immutable receipt."""
    db.execute(
        "INSERT INTO controls(job,environment) VALUES (?,?)",
        (bind_digest(job.job), bind_digest(job.environment)),
    )


def clear_cancel(db: sqlite3.Connection, job: Digest) -> None:
    """Return a pending control to idle without reviving a tombstone."""
    db.execute(
        "UPDATE controls SET pruned=NULL WHERE job=? AND pruned=0",
        _control_args(db, job),
    )


def request_cancel(db: sqlite3.Connection, job: Digest) -> None:
    """Record intent, for example store.request_cancel(job)."""
    args = _control_args(db, job)
    db.execute(
        "UPDATE controls SET pruned=0 WHERE job=? AND pruned IS NULL",
        args,
    )


def discard(db: sqlite3.Connection, job: Digest) -> None:
    """Remove only selected job details, for example store.discard(done)."""
    args = _control_args(db, job)
    db.execute(
        "UPDATE controls SET pruned=1, revision=randomblob(32),"
        " sequence=(SELECT max(sequence)+1 FROM controls)"
        " WHERE job=? AND pruned IS NOT 1",
        args,
    )
    db.execute("DELETE FROM target_refusals WHERE job=?", args)
    db.execute("DELETE FROM workers WHERE job=?", args)
    db.execute("DELETE FROM job_history WHERE job=?", args)
    db.execute(
        "DELETE FROM artefacts WHERE event IN (SELECT event FROM events "
        "JOIN steps USING(step) WHERE job=?)",
        args,
    )
    db.execute(
        "DELETE FROM events WHERE step IN (SELECT step FROM steps WHERE job=?)",
        args,
    )
    db.execute("DELETE FROM steps WHERE job=?", args)


def _control_args(db: sqlite3.Connection, job: Digest) -> tuple[bytes]:
    """Refuse partial retention changes outside an active writer.

    Returns
    -------
    tuple[bytes]
        Job key for each statement in the writer transaction.

    Raises
    ------
    LedgerError
        When there is no reservation.
    """
    if db.in_transaction:
        return (bind_digest(job),)
    message = "control transaction required"
    raise LedgerError(message)
