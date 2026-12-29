"""Store and read typed job transition history in the SQLite ledger.

The ledger adapter calls record inside the writer transaction to bind each
change to its job and effect evidence. The read-only observer calls history
to reconstruct the ordered changes for replay by the application service.
The pure domain transition relation decides which changes are legal.
"""

import sqlite3

from khufu.adapters.ledger_schema import bind_digest, restore_digest
from khufu.domain import jobs as j
from khufu.domain.ledger import Digest, Event, LedgerError

HISTORY = (
    "CREATE TABLE job_history (sequence INTEGER PRIMARY KEY,"
    " job BLOB NOT NULL REFERENCES jobs,"
    " action TEXT NOT NULL CHECK(action IN ('queued','running','failed','cancelled',"
    "'succeeded','timed_out','interrupted','reconciling','indeterminate',"
    "'intent','outcome','retry')),"
    " step BLOB REFERENCES steps,"
    " attempt BLOB CHECK(length(attempt)=32),"
    " event BLOB UNIQUE REFERENCES events(event),"
    " effect INTEGER CHECK(effect BETWEEN 1 AND 5),"
    " inputs BLOB CHECK(length(inputs)=32),"
    " observer BLOB CHECK(length(observer)=32),"
    " retry INTEGER CHECK(retry IN (1,2)),"
    " recovery INTEGER CHECK(recovery IN (1,2)),"
    " result INTEGER CHECK(result BETWEEN 1 AND 4),"
    " evidence BLOB CHECK(length(evidence)=32),"
    " CHECK((action IN ('intent','outcome','retry'))=(step IS NOT NULL)),"
    " CHECK((step IS NOT NULL)=(attempt IS NOT NULL)),"
    " CHECK((action IN ('intent','outcome'))=(event IS NOT NULL)),"
    " CHECK((action='intent')=(effect IS NOT NULL)),"
    " CHECK((action='intent')=(inputs IS NOT NULL)),"
    " CHECK((action='intent')=(observer IS NOT NULL)),"
    " CHECK((action='intent')=(retry IS NOT NULL)),"
    " CHECK((action='intent')=(recovery IS NOT NULL)),"
    " CHECK((action='outcome')=(result IS NOT NULL)),"
    " CHECK((action='outcome')=(evidence IS NOT NULL))) STRICT"
)
INDEX = "CREATE INDEX job_sequence ON job_history(job,sequence)"


def record(
    db: sqlite3.Connection, job: Digest, change: j.Change, event: Digest | None
) -> None:
    """Append a validated transition, for example record(db, job, state, None).

    Raises
    ------
    LedgerError
        If a step belongs to another job or the transaction is absent.
    """
    owner = bind_digest(job)
    if not db.in_transaction:
        message = "ledger transaction required"
        raise LedgerError(message)
    if isinstance(change, j.State):
        db.execute(
            "INSERT INTO job_history(job,action) VALUES (?,?)", (owner, change.value)
        )
        return
    ids = _identity(db, owner, change)
    if isinstance(change, j.RetryRequest):
        db.execute(
            "INSERT INTO job_history(job,step,attempt,action) VALUES (?,?,?,'retry')",
            ids,
        )
        return
    _record_effect(db, ids, change, _checked_event(job, change, event))


def _checked_event(
    job: Digest, change: j.Intent | j.Observation, event: Digest | None
) -> Event:
    """Check the attempt binding before looking up the stored event.

    Returns
    -------
    Event
        The expected fingerprint, step and kind.

    Raises
    ------
    LedgerError
        If no fingerprint matches the supplied attempt.
    """
    if event is None:
        message = "missing ledger event"
        raise LedgerError(message)
    expected = j.effect_event(job, change)
    if event != expected.event:
        message = "unrelated ledger event"
        raise LedgerError(message)
    return expected


def _identity(
    db: sqlite3.Connection,
    owner: bytes,
    change: j.Intent | j.Observation | j.RetryRequest,
) -> tuple[bytes, bytes, bytes]:
    """Bind step and attempt to a verified job.

    Returns
    -------
    tuple[bytes,bytes,bytes]
        Job, step and attempt identity.

    Raises
    ------
    LedgerError
        If another job owns the step.
    """
    step = bind_digest(change.step)
    if not db.execute(
        "SELECT 1 FROM steps WHERE step=? AND job=?", (step, owner)
    ).fetchone():
        message = "unrelated ledger step"
        raise LedgerError(message)
    return (owner, step, bind_digest(change.attempt))


def _record_effect(
    db: sqlite3.Connection,
    ids: tuple[bytes, bytes, bytes],
    change: j.Intent | j.Observation,
    event: Event,
) -> None:
    """Bind the matching version 1 event to its classified history row.

    Raises
    ------
    LedgerError
        If the event is absent, belongs to another step or has the wrong kind.
    """
    fingerprint = bind_digest(event.event)
    if not db.execute(
        "SELECT 1 FROM events WHERE event=? AND step=? AND kind=?",
        (fingerprint, ids[1], event.kind.value),
    ).fetchone():
        message = "unrelated ledger event"
        raise LedgerError(message)
    if isinstance(change, j.Intent):
        db.execute(
            "INSERT INTO job_history(job, step, attempt, event, action, effect, "
            "inputs, observer, retry, recovery) VALUES (?, ?, ?, ?, 'intent', ?, "
            "?, ?, ?, ?)",
            (
                *ids,
                fingerprint,
                change.effect.value,
                bind_digest(change.inputs),
                bind_digest(change.observer),
                change.retry.value,
                change.recovery.value,
            ),
        )
    else:
        db.execute(
            "INSERT INTO job_history(job, step, attempt, event, action, result, "
            "evidence) VALUES (?, ?, ?, ?, 'outcome', ?, ?)",
            (
                *ids,
                fingerprint,
                change.result.value,
                bind_digest(change.evidence),
            ),
        )


def _decode(row: sqlite3.Row) -> j.Change:
    """Decode closed action and policy fields.

    Returns
    -------
    j.Change
        An immutable transition.
    """
    action = row["action"]
    if row["step"] is None:
        return j.State(action)
    step = restore_digest(row["step"])
    attempt = restore_digest(row["attempt"])
    if action == "retry":
        return j.RetryRequest(step, attempt)
    if action == "outcome":
        return j.Observation(
            step, attempt, j.Result(row["result"]), restore_digest(row["evidence"])
        )
    return j.Intent(
        step,
        attempt,
        j.Effect(row["effect"]),
        restore_digest(row["inputs"]),
        restore_digest(row["observer"]),
        j.Retry(row["retry"]),
        j.Recovery(row["recovery"]),
    )


def history(db: sqlite3.Connection, job: Digest) -> tuple[j.Change, ...]:
    """Recover ordered changes, for example history(db, job).

    Returns
    -------
    tuple[j.Change,...]
        The complete replay input.

    Raises
    ------
    LedgerError
        If the job is unknown or has unclassified legacy evidence.
    """
    owner = bind_digest(job)
    rows = db.cursor()
    rows.row_factory = sqlite3.Row
    # Reuse the job binding so legacy evidence is evaluated once per snapshot.
    rows.execute(
        "SELECT h.*, EXISTS (SELECT 1 FROM events e JOIN steps s USING(step) "
        "LEFT JOIN job_history j USING(event) WHERE s.job=?1 AND "
        "j.event IS NULL) AS legacy FROM jobs LEFT JOIN job_history h ON "
        "h.job=jobs.job WHERE jobs.job=?1 AND NOT EXISTS (SELECT 1 FROM controls c "
        "WHERE c.job=jobs.job AND c.pruned) ORDER BY h.sequence",
        (owner,),
    )
    first = rows.fetchone()
    if first is None or first["legacy"]:
        message = "unavailable job history"
        raise LedgerError(message)
    if first["sequence"] is None:
        return ()
    return (_decode(first), *map(_decode, rows))
