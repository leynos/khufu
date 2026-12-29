"""Read the ledger through one SQLite connection owned by the opener."""

import sqlite3
import typing as typ

from khufu.adapters import job_history, job_snapshot, local_starts, target_records
from khufu.adapters import ledger_schema as schema
from khufu.adapters.image_records import ImageQueries
from khufu.adapters.ledger_schema import bind_digest, restore_digest
from khufu.domain import ledger as model
from khufu.domain.plan_shape import canonical_plan
from khufu.domain.plans import MAX_PLAN_BYTES
from khufu.domain.submission import Mode
from khufu.domain.supervision import Attempt, Stop, Worker, valid_invocation

if typ.TYPE_CHECKING:
    import contextlib

    from khufu.domain.jobs import Change
    from khufu.domain.ledger import Digest


_PAGE = 100
_MAX_WINDOW = 201


class SQLiteReader(ImageQueries):
    """Typed queries shared by observers and transactional writers."""

    def __init__(self, db: sqlite3.Connection) -> None:
        """Retain the connection for this context only."""
        self._db = db

    def _query(self, sql: str, values: tuple[bytes | int | None, ...]) -> list[tuple]:
        """Translate failures while SQLite is reading the result.

        Returns
        -------
        list[tuple]
            Rows materialized before leaving the storage boundary.

        Raises
        ------
        LedgerError
            If the query or row retrieval fails.
        """
        try:
            return self._db.execute(sql, values).fetchall()
        except sqlite3.Error:
            message = "ledger query failed"
            raise model.LedgerError(message) from None

    def plan_body(self, identity: model.Plan) -> bytes:
        """Return the exact committed bytes for a scoped digest.

        Returns
        -------
        bytes
            The immutable redacted projection.

        Raises
        ------
        LedgerError
            If the reference is absent, corrupt or outside the storage bound.
        """
        rows = self._query(
            "SELECT body FROM plan_bodies JOIN plans USING(plan,environment)"
            " JOIN environments USING(environment) WHERE plan=? AND environment=?"
            " AND typeof(body)='blob' AND length(body) BETWEEN 1 AND ?",
            (
                bind_digest(identity.plan),
                bind_digest(identity.environment),
                MAX_PLAN_BYTES,
            ),
        )
        data = rows[0][0] if rows else b""
        if model.Digest.of(data) != identity.plan or not canonical_plan(data):
            message = "unavailable plan body"
            raise model.LedgerError(message)
        return data

    def lookup[T: model.Record](self, kind: type[T], *identity: Digest) -> T | None:
        """Find a row, for example store.lookup(Environment, digest).

        Returns
        -------
        T | None
            A typed record if present.

        Invalid references or unavailable storage propagate LedgerError.
        """
        table = schema.TABLES[kind]
        clause = " AND ".join(f"{col}=?" for col in table.key.split(","))
        rows = self._query(
            " ".join(("SELECT * FROM", table.name, "WHERE", clause)),
            tuple(map(bind_digest, identity)),
        )
        if not rows:
            return None
        (row,) = rows
        if kind is model.Event:
            return typ.cast("T", schema.decode_event(row[1:]))
        return kind(*(restore_digest(part) for part in row))

    def _references[T: (model.Plan, model.Inventory, model.Step, model.Artefact)](
        self, kind: type[T], parent: Digest
    ) -> tuple[T, ...]:
        """Read a two-digest relation using its closed table declaration.

        Returns
        -------
        tuple[T, ...]
            Records matching the parent in stable child order.
        """
        table = schema.TABLES[kind]
        child, owner = table.columns.split(",")
        parts = ("SELECT", child, "FROM", table.name, "WHERE", owner, "=? ORDER BY 1")
        sql = " ".join(parts)
        rows = self._query(sql, (bind_digest(parent),))
        return tuple(kind(restore_digest(row[0]), parent) for row in rows)

    def owned[T: (model.Plan, model.Inventory)](
        self, kind: type[T], environment: Digest
    ) -> tuple[T, ...]:
        """Enumerate scoped references, for example store.owned(Plan, owner).

        Returns
        -------
        tuple[T, ...]
            Plans or resources in digest order.

        Raises
        ------
        LedgerError
            On invalid relations, malformed references or unavailable storage.
        """
        if kind not in {model.Plan, model.Inventory}:
            message = "invalid environment relation"
            raise model.LedgerError(message)
        return self._references(kind, environment)

    def steps(self, job: Digest) -> tuple[model.Step, ...]:
        """Enumerate steps, for example store.steps(job_id).

        Returns
        -------
        tuple[model.Step, ...]
            All steps for this job in digest order.

        Invalid references or unavailable storage propagate LedgerError.
        """
        return self._references(model.Step, job)

    def artefacts(self, event: Digest) -> tuple[model.Artefact, ...]:
        """Enumerate artefacts, for example store.artefacts(event_id).

        Returns
        -------
        tuple[model.Artefact, ...]
            All artefacts for this event in digest order.

        Invalid references or unavailable storage propagate LedgerError.
        """
        return self._references(model.Artefact, event)

    def events(self, job: Digest) -> tuple[model.Event, ...]:
        """Read a job history, for example store.events(job.job).

        Returns
        -------
        tuple[model.Event,...]
            Intent and outcome records in commit order.

        Invalid references or unavailable storage propagate LedgerError.
        """
        rows = self._query(
            "SELECT event,events.step,kind FROM events "
            "JOIN steps USING(step) WHERE job=? ORDER BY sequence",
            (bind_digest(job),),
        )
        return tuple(schema.decode_event(row) for row in rows)

    def observation(self) -> contextlib.AbstractContextManager[None]:
        """Pin a single poll with reader.observation().

        Returns
        -------
        AbstractContextManager[None]
            The snapshot shared by all queries in this poll.
        """
        return job_snapshot.observation(self._db)

    def history(self, job: Digest) -> tuple[Change, ...]:
        """Read typed changes in order.

        Returns
        -------
        tuple[Change,...]
            The immutable replay sequence.

        Raises
        ------
        LedgerError
            On inaccessible history, an unknown job or legacy evidence.
        """
        try:
            return job_history.history(self._db, job)
        except sqlite3.Error:
            message = "ledger unavailable"
            raise model.LedgerError(message) from None

    def execution_mode(self, job: Digest) -> Mode | None:
        """Read durable ownership, for example store.execution_mode(job).

        Returns
        -------
        Mode | None
            No inferred ownership for legacy jobs.

        Raises
        ------
        LedgerError
            For a damaged mode field.
        """
        rows = self._query(
            "SELECT mode FROM execution_modes WHERE job=?", (bind_digest(job),)
        )
        try:
            return Mode(rows[0][0]) if rows else None
        except ValueError:
            message = "invalid execution mode"
            raise model.LedgerError(message) from None

    def job_ids(
        self, *, after: Digest | None = None, environment: Digest | None = None
    ) -> tuple[Digest, ...]:
        """List up to 100 identities, for example store.job_ids(after=last).

        Returns
        -------
        tuple[Digest,...]
            Stable keyset page without tombstones.
        """
        _, jobs = self.job_page(
            bind_digest(after) if after else b"",
            bind_digest(environment) if environment else None,
            _PAGE,
        )
        return jobs

    def job_page(
        self, after: bytes, environment: bytes | None, limit: int
    ) -> tuple[str, tuple[Digest, ...]]:
        """Seek past a digest, for example reader.job_page(b"", None, 21).

        Returns
        -------
        tuple[str, tuple[Digest, ...]]
            One snapshot, including the collection revision and lookahead.

        Raises
        ------
        LedgerError
            For a window beyond the list limit plus one lookahead.
        """
        if not 1 <= limit <= _MAX_WINDOW:
            message = "invalid job window"
            raise model.LedgerError(message)
        query = (
            "SELECT (SELECT revision FROM controls ORDER BY sequence DESC LIMIT 1),job "
            "FROM controls WHERE pruned IS NOT 1 AND job>?"
        )
        values: tuple[bytes, ...] = (after,)
        if environment is not None:
            query += " AND environment=?"
            values += (environment,)
        rows = self._query(query + " ORDER BY job LIMIT ?", (*values, limit))
        revision = rows[0][0].hex() if rows else ""
        return revision, tuple(restore_digest(row[1]) for row in rows)

    def lock_conflict(self, job: Digest) -> bool:
        """Inspect the latest invocation, for example reader.lock_conflict(job).

        Returns
        -------
        bool
            Whether the verified worker reported its reserved lock expiry exit.
        """
        rows = self._query(
            "SELECT invocation,finalized,result,status FROM workers"
            " WHERE job=? ORDER BY attempt DESC LIMIT 1",
            (bind_digest(job),),
        )
        if not rows or rows[0][1:] != (1, "exit-code", "5"):
            return False
        return valid_invocation(rows[0][0] or "")

    def worker(self, job: model.Digest) -> Worker | None:
        """Read the newest attempt, for example store.worker(job).

        Returns
        -------
        Worker | None
            Typed status or no committed dispatch.
        """
        row = self._db.execute(
            "SELECT attempt,invocation,denied,finalized,result,status,event "
            "FROM workers "
            "LEFT JOIN worker_events USING(job,attempt) "
            "WHERE job=? ORDER BY attempt DESC LIMIT 1",
            (bind_digest(job),),
        ).fetchone()
        if row is None:
            return None
        number, identity, denied, finalized, result, status, event = row
        stop = Stop(result, status, event) if finalized else None
        return Worker(Attempt(job, number), identity, stop, denied=bool(denied))

    def local_refusal(self, attempt: Attempt) -> typ.Literal["LOCAL_ARGUMENT"] | None:
        """Read the verified local reason for this attempt.

        Returns
        -------
        Literal["LOCAL_ARGUMENT"] | None
            The closed reason or no retained refusal.
        """
        return local_starts.read(self._db, attempt)

    def target_refusal(self, job: Digest) -> Attempt | None:
        """Read a target refusal, for example store.target_refusal(job).

        Returns
        -------
        Attempt | None
            The verified attempt or no retained receipt.
        """
        return target_records.read(self._db, job)

    def has_open_control(self, job: model.Job) -> bool:
        """Check control presence, for example store.has_open_control(job).

        Returns
        -------
        bool
            Whether this job has an empty, environment-bound control slot.
        """
        rows = self._query(
            "SELECT 1 FROM controls WHERE job=? AND environment=? AND pruned IS NULL",
            (bind_digest(job.job), bind_digest(job.environment)),
        )
        return bool(rows)

    def control(self, job: Digest) -> str | None:
        """Read a durable request, for example store.control(job).

        Returns
        -------
        str | None
            Pending cancellation, a retention tombstone or no request.

        Raises
        ------
        LedgerError
            For an unknown marker in the ledger.
        """
        markers = {None: None, (None,): None, (0,): "cancelling", (1,): "pruned"}
        query = "SELECT pruned FROM controls WHERE job=?"
        rows = self._query(query, (bind_digest(job),))
        row = rows[0] if rows else None
        try:
            return markers[row]
        except KeyError:
            message = "invalid control marker"
            raise model.LedgerError(message) from None

    def cancelling(self, job: Digest) -> bool:
        """Check pending cancellation, for example store.cancelling(job).

        Returns
        -------
        bool
            Whether a cancellation request is recorded.
        """
        return self.control(job) == "cancelling"

    def selected(self, reference: bytes) -> Digest | None:
        """Resolve an exact, public job reference, for example selected(raw_id).

        Returns
        -------
        Digest | None
            Only a stored, unpruned identity can authorize further lookup.
        """
        rows = self._query(
            "SELECT j.job FROM jobs j LEFT JOIN controls c USING(job) "
            "WHERE j.job=? AND coalesce(c.pruned,0)=0",
            (reference,),
        )
        return restore_digest(rows[0][0]) if rows else None
