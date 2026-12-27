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


def request_cancel(db: sqlite3.Connection, job: Digest) -> None:
    """Record intent, for example store.request_cancel(job)."""
    args = _control_args(db, job)
    db.execute(
        "INSERT INTO controls VALUES (?,0) ON CONFLICT(job) DO NOTHING",
        args,
    )


def discard(db: sqlite3.Connection, job: Digest) -> None:
    """Remove only selected job details, for example store.discard(done)."""
    args = _control_args(db, job)
    db.execute(
        "INSERT INTO controls VALUES (?,1) ON CONFLICT(job) DO UPDATE SET pruned=1",
        args,
    )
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
