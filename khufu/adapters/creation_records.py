"""Creation evidence on the ledger's reserved SQLite writer."""

import contextlib
import typing as typ

from khufu.adapters.ledger_schema import bind_digest, restore_digest
from khufu.domain import environment
from khufu.domain import ledger as m
from khufu.domain.submission import Request

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import sqlite3


def _scope(job: m.Job, operation: tuple[str, str]) -> bytes:
    """Use the submission codec for both create and resume paths.

    Returns
    -------
    bytes
        Canonical scope independent of key and plan.
    """
    return bind_digest(
        Request(m.Plan(job.plan, job.environment), operation, job.job).scope
    )


class CreationRecords:
    """Keep SQL and byte bounds private to the creation writer."""

    _db: sqlite3.Connection

    @contextlib.contextmanager
    def _creation_writer(self) -> cabc.Generator[sqlite3.Connection]:
        """Require one snapshot for authorization and any resulting writes.

        Yields
        ------
        sqlite3.Connection
            The existing writer, for example during intent recording.

        Raises
        ------
        LedgerError
            On missing transaction or SQLite failure.
        """
        import sqlite3

        if not self._db.in_transaction:
            msg = "creation transaction required"
            raise m.LedgerError(msg)
        try:
            yield self._db
        except sqlite3.Error:
            msg = "creation transaction failed"
            raise m.LedgerError(msg) from None

    def save_creation(
        self, job: m.Job, key: m.Digest, creation: environment.Creation
    ) -> None:
        """Insert the request, for example after registering the supervised mode."""
        values = tuple(map(bind_digest, (job.job, job.environment, job.plan, key)))
        with self._creation_writer() as db:
            db.execute(
                "INSERT INTO creation_requests VALUES (?,?,?,?,?,?)",
                (*values, creation.environment_id.encode("ascii"), creation.encoding),
            )

    def creation_request(self, job: m.Job) -> tuple[environment.Creation, m.Digest]:
        """Verify the reverse mapping before restoring public inputs.

        Returns
        -------
        tuple[environment.Creation, m.Digest]
            For example, a keyed resume leaves the creation key unchanged.

        Raises
        ------
        LedgerReferenceError
            For legacy work, ambiguous aliases or malformed bytes.
        """
        identity, env, plan = map(bind_digest, (job.job, job.environment, job.plan))
        with self._creation_writer() as db:
            row = db.execute(
                "SELECT name,body,key FROM creation_requests"
                " JOIN controls USING(job,environment)"
                " JOIN environments USING(environment)"
                " WHERE job=? AND environment=? AND plan=? AND typeof(name)='blob'"
                " AND length(name) BETWEEN 1 AND ? AND typeof(body)='blob'"
                " AND length(body) BETWEEN 1 AND ? AND length(key)=32",
                (
                    identity,
                    env,
                    plan,
                    environment.MAX_NAME_BYTES,
                    environment.MAX_CREATION_BYTES,
                ),
            ).fetchone()
            # Only same-environment resume keys may coexist with the original.
            aliases = db.execute(
                "SELECT environment=?,scope=?,CASE WHEN length(key)=32 THEN key END"
                " FROM idempotency WHERE job=? AND"
                " (scope<>? OR environment<>? OR length(key)<>32) LIMIT 2",
                (
                    env,
                    _scope(job, ("environment", "create")),
                    identity,
                    _scope(job, ("jobs", "resume")),
                    env,
                ),
            ).fetchall()
        if row and aliases == [(1, 1, row[2])]:
            try:
                return environment.restore(row[0], row[1]), restore_digest(row[2])
            except ValueError:
                pass
        msg = "invalid creation reference"
        raise m.LedgerReferenceError(msg)

    def creation_rivals(self, job: m.Job) -> cabc.Iterator[m.Digest]:
        """Check the target inside the same writer as the new intent.

        Yields
        ------
        m.Digest
            Other creation jobs, including workers with missing steps.

        Raises
        ------
        LedgerReferenceError
            If the environment has already been claimed.
        """
        with self._creation_writer() as db:
            env = bind_digest(job.environment)
            if db.execute(
                "SELECT 1 FROM readiness WHERE environment=?1"
                " UNION ALL SELECT 1 FROM inventories WHERE environment=?1",
                (env,),
            ).fetchone():
                msg = "existing environment identity"
                raise m.LedgerReferenceError(msg)
            rows = db.execute(
                "SELECT job FROM jobs WHERE environment=? AND job<>?"
                " AND NOT EXISTS (SELECT 1 FROM controls"
                " WHERE job=jobs.job AND pruned=1)"
                " AND (EXISTS (SELECT 1 FROM creation_requests WHERE job=jobs.job)"
                " OR EXISTS (SELECT 1 FROM idempotency"
                " WHERE job=jobs.job AND scope=?))",
                (env, bind_digest(job.job), _scope(job, ("environment", "create"))),
            )
            for row in rows:
                yield restore_digest(row[0])

    def requires_readiness(self, job: m.Job, *, succeeded: bool) -> bool:
        """Check either retained link before pruning.

        Returns
        -------
        bool
            True for a successful creation or any retained readiness row.
        """
        with self._creation_writer() as db:
            return (
                db.execute(
                    "SELECT 1 FROM creation_requests WHERE job=?1 AND ?2"
                    " UNION ALL SELECT 1 FROM readiness WHERE job=?1"
                    " UNION ALL SELECT 1 FROM idempotency"
                    " WHERE job=?1 AND ?2 AND scope=?3",
                    (
                        bind_digest(job.job),
                        succeeded,
                        _scope(job, ("environment", "create")),
                    ),
                ).fetchone()
                is not None
            )

    def save_readiness(self, job: m.Job, body: bytes) -> None:
        """Insert once, for example after registering the inventory digest."""
        with self._creation_writer() as db:
            db.execute(
                "INSERT INTO readiness VALUES (?,?,?,?)",
                (
                    bind_digest(job.environment),
                    bind_digest(job.job),
                    bind_digest(m.Digest.of(body)),
                    body,
                ),
            )

    def readiness_record(self, job: m.Job) -> tuple[m.Digest, bytes]:
        """Read one bounded record with a matching inventory entry.

        Returns
        -------
        tuple[m.Digest, bytes]
            The inventory digest and canonical identity candidate.

        Raises
        ------
        LedgerReferenceError
            For broken inventory, identity or job references.
        """
        with self._creation_writer() as db:
            row = db.execute(
                "SELECT resource,identity FROM readiness"
                " JOIN inventories USING(resource,environment)"
                " WHERE job=? AND environment=? AND length(resource)=32"
                " AND typeof(identity)='blob' AND length(identity) BETWEEN 1 AND 16384"
                " AND NOT EXISTS (SELECT 1 FROM job_history h LEFT JOIN events e"
                " ON e.event=h.event WHERE h.job=readiness.job"
                " AND h.action IN ('intent','outcome') AND (e.step IS NOT h.step"
                " OR e.kind IS NOT CASE h.action WHEN 'intent' THEN 1 ELSE 2 END))",
                (bind_digest(job.job), bind_digest(job.environment)),
            ).fetchone()
        if row is None:
            raise m.LedgerReferenceError
        return restore_digest(row[0]), row[1]
