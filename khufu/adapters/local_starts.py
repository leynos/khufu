"""Retain local argument refusals before a manager invocation can exist.

Both connections verify the worker reservation against its current control.
Only the caller holding the ledger writer may store the refusal.
"""

import sqlite3
import typing as typ

from khufu.adapters.ledger_schema import bind_digest
from khufu.domain import ledger as m
from khufu.domain.submission import Mode

if typ.TYPE_CHECKING:
    from khufu.domain.supervision import Attempt

# One predicate serves both admission and independent receipt verification.
_CHECK = (
    "WITH eligible AS (SELECT w.job,w.attempt FROM workers w "
    "JOIN controls c USING(job) "
    "JOIN jobs j ON j.job=w.job AND j.environment=c.environment "
    "JOIN execution_modes e ON e.job=w.job "
    "WHERE w.job=? AND e.mode=? AND c.pruned IS NULL "
    "AND w.invocation IS NULL AND NOT w.denied AND NOT w.finalized "
    "AND w.result IS NULL AND w.status IS NULL "
    "AND NOT EXISTS(SELECT 1 FROM worker_events f "
    "WHERE f.job=w.job AND f.attempt=w.attempt) "
    "AND w.attempt=(SELECT max(attempt) FROM workers WHERE job=w.job)) "
    "SELECT r.reason,r.attempt,e.attempt,CASE WHEN r.job IS NOT NULL THEN "
    "(SELECT group_concat(action) FROM (SELECT action FROM job_history "
    "WHERE job=?1 ORDER BY sequence DESC LIMIT 3)) END FROM (SELECT ?1 AS job) "
    "LEFT JOIN local_refusals r USING(job) LEFT JOIN eligible e USING(job)"
)


def _check(
    db: sqlite3.Connection, job: m.Digest
) -> tuple[str | None, int | None, int | None, str | None]:
    """Read the recorded and eligible attempts from one snapshot.

    Returns
    -------
    tuple[str | None, int | None, int | None, str | None]
        Reason, linked attempt, current eligible attempt and latest transitions.
    """
    return db.execute(_CHECK, (bind_digest(job), Mode.SUPERVISED)).fetchone()


def read(
    db: sqlite3.Connection, attempt: Attempt
) -> typ.Literal["LOCAL_ARGUMENT"] | None:
    """Read the exact receipt, for example reader.local_refusal(worker.attempt).

    Returns
    -------
    Literal["LOCAL_ARGUMENT"] | None
        Only an explicit refusal of this reservation.

    Raises
    ------
    LedgerError
        For unreadable evidence.
    LedgerReferenceError
        For inconsistent evidence.
    """
    try:
        reason, linked, number, history = _check(db, attempt.job)
    except sqlite3.Error:
        message = "local refusal unavailable"
        raise m.LedgerError(message) from None
    if linked is None:
        return None
    expected = ("LOCAL_ARGUMENT", attempt.number, attempt.number)
    if (
        reason,
        linked,
        number,
    ) != expected or history != "failed,reconciling,interrupted":
        message = "inconsistent local refusal"
        raise m.LedgerReferenceError(message)
    return "LOCAL_ARGUMENT"


def reserve(db: sqlite3.Connection, attempt: Attempt) -> bool:
    """Bind the untouched attempt, for example store.reserve_local_refusal(task).

    Returns
    -------
    bool
        False if another writer already changed the reservation.

    Raises
    ------
    LedgerError
        For missing authority, duplicate evidence or database failure.
    """
    if not db.in_transaction:
        message = "local refusal transaction required"
        raise m.LedgerError(message)
    try:
        if _check(db, attempt.job)[2] != attempt.number:
            return False
        db.execute(
            "INSERT INTO local_refusals VALUES (?,?,'LOCAL_ARGUMENT')",
            (bind_digest(attempt.job), attempt.number),
        )
    except sqlite3.Error:
        message = "local refusal write failed"
        raise m.LedgerError(message) from None
    return True


def require_replaceable(db: sqlite3.Connection, job: m.Digest) -> None:
    """Protect refused reservations against late replies and direct discard.

    Raises
    ------
    LedgerError
        If the job already has a durable local refusal.
    """
    try:
        row = db.execute(
            "SELECT 1 FROM local_refusals WHERE job=?", (bind_digest(job),)
        ).fetchone()
    except sqlite3.Error:
        message = "local refusal unavailable"
        raise m.LedgerError(message) from None
    if row:
        message = "local refusal retained"
        raise m.LedgerError(message)
