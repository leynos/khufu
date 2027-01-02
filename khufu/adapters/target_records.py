"""Store the one permitted target refusal for a supervised worker attempt.

Both connections validate the same relational evidence. Only the writer
accepts new receipts and it cannot classify a worker that has already stopped.
"""

import sqlite3

from khufu.adapters.ledger_schema import bind_digest
from khufu.domain import ledger as m
from khufu.domain.submission import Mode
from khufu.domain.supervision import Attempt, Worker, valid_invocation

# A single statement verifies the latest worker and its control slot. A
# missing join must invalidate a receipt, never silently hide it.
_READ = (
    "SELECT r.attempt, w.invocation FROM target_refusals r LEFT JOIN workers w "
    "ON r.job=w.job AND r.attempt=w.attempt AND r.invocation=w.invocation "
    "AND NOT w.denied AND w.attempt=(SELECT max(attempt) FROM workers WHERE job=r.job) "
    "AND EXISTS(SELECT 1 FROM controls c JOIN jobs j USING(job,environment) "
    "WHERE c.job=r.job AND c.pruned IS NULL) "
    "AND EXISTS(SELECT 1 FROM execution_modes WHERE job=r.job AND mode=?) "
    "WHERE r.job=?"
)
_WRITE = (
    "INSERT INTO target_refusals SELECT w.job,w.attempt,w.invocation FROM workers w "
    "JOIN controls c ON c.job=w.job JOIN jobs j ON j.job=c.job "
    "AND j.environment=c.environment JOIN execution_modes e ON e.job=w.job "
    "WHERE w.job=? AND c.pruned IS NULL AND e.mode=? AND NOT w.denied "
    "AND w.attempt=(SELECT max(attempt) FROM workers WHERE job=w.job) "
    "AND w.attempt=? AND w.invocation=? AND NOT w.finalized"
)


def read(db: sqlite3.Connection, job: m.Digest) -> Attempt | None:
    """Return the retained worker attempt, for example reader.target_refusal(job).

    Returns
    -------
    Attempt | None
        The verified attempt or no retained refusal.

    Raises
    ------
    LedgerError
        For unavailable refusal evidence.
    LedgerReferenceError
        For inconsistent refusal evidence.
    """
    try:
        key = bind_digest(job)
        row = db.execute(_READ, (Mode.SUPERVISED, key)).fetchone()
    except sqlite3.Error:
        message = "target refusal read failed"
        raise m.LedgerError(message) from None
    if row is None:
        return None
    number, invocation = row
    if not invocation or not valid_invocation(invocation):
        message = "invalid target refusal"
        raise m.LedgerReferenceError(message)
    return Attempt(job, number)


def _parameters(owner: Worker) -> tuple[bytes, Mode, int, str]:
    """Bind the supervised invocation, for example _parameters(worker).

    Returns
    -------
    tuple[bytes, Mode, int, str]
        The exact scope for the conditional insert.

    Raises
    ------
    LedgerReferenceError
        For an absent or invalid worker claim.
    """
    if not owner.invocation or not valid_invocation(owner.invocation):
        message = "missing refusal invocation"
        raise m.LedgerReferenceError(message)
    attempt = owner.attempt
    return bind_digest(attempt.job), Mode.SUPERVISED, attempt.number, owner.invocation


def save(db: sqlite3.Connection, owner: Worker) -> None:
    """Insert one refusal, for example store.save_target_refusal(worker).

    Raises
    ------
    LedgerError
        For a missing transaction or failed insert.
    LedgerReferenceError
        For a stale reference.
    """
    if not db.in_transaction:
        message = "target refusal transaction required"
        raise m.LedgerError(message)
    result = db.execute(_WRITE, _parameters(owner))
    if result.rowcount != 1:
        message = "stale target refusal"
        raise m.LedgerReferenceError(message)
