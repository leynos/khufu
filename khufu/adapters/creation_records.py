"""Creation evidence on the ledger's reserved SQLite writer."""

import contextlib
import typing as typ

from khufu.adapters.ledger_schema import bind_digest, restore_digest
from khufu.domain import bootstrap, environment, identity_codec
from khufu.domain import ledger as m
from khufu.domain.submission import Request
from khufu.ports.supervision import CreationFacts

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import sqlite3


MAX_NAME_BYTES = 49
MAX_CREATION_BYTES = 16_384


def _bounded(value: bytes, limit: int) -> bool:
    """Check the stored type and byte cap before decoding.

    Returns
    -------
    bool
        For example, an empty body always fails.
    """
    return type(value) is bytes and 1 <= len(value) <= limit


def restore_creation(name: bytes, body: bytes) -> environment.Creation:
    """Recover public inputs without treating replay as a fresh host check.

    Returns
    -------
    Creation
        For example, restore_creation(b"preview", frozen.encoding) retains the name.

    Raises
    ------
    ValueError
        If the stored body is malformed or the candidate has changed.
    InvalidEnvironmentError
        For a malformed name.
    """
    if not _bounded(name, MAX_NAME_BYTES) or not name.isascii():
        msg = "Invalid environment identifier"
        raise environment.InvalidEnvironmentError(msg)
    if not _bounded(body, MAX_CREATION_BYTES):
        msg = "Invalid creation body"
        raise ValueError(msg)
    # The single supported topology lets us compare without parsing stored JSON.
    creation = environment.candidate(name.decode("ascii"))
    if body != creation.encoding:
        msg = "Unexpected creation body"
        raise ValueError(msg)
    return creation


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
    def _creation_writer(self) -> cabc.Generator[sqlite3.Cursor]:
        """Require one snapshot for authorization and any resulting writes.

        Yields
        ------
        sqlite3.Cursor
            A scoped cursor, for example during intent recording.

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
            with contextlib.closing(self._db.cursor()) as cursor:
                yield cursor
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
                    MAX_NAME_BYTES,
                    MAX_CREATION_BYTES,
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
                return restore_creation(row[0], row[1]), restore_digest(row[2])
            except ValueError:
                pass
        msg = "invalid creation reference"
        raise m.LedgerReferenceError(msg)

    def creation_rivals(self, job: m.Job) -> cabc.Generator[m.Digest]:
        """Stream unpruned creation jobs under the current writer.

        Yields
        ------
        m.Digest
            Other creation jobs, including workers with missing steps.
        """
        with self._creation_writer() as db:
            env = bind_digest(job.environment)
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

    def creation_facts(self, job: m.Job) -> CreationFacts:
        """Project independent links even if a related row has gone missing.

        Returns
        -------
        CreationFacts
            For example, an orphan inventory still reports its own presence.
        """
        with self._creation_writer() as db:
            row = db.execute(
                "SELECT EXISTS(SELECT 1 FROM readiness WHERE environment=?1),"
                " EXISTS(SELECT 1 FROM inventories WHERE environment=?1),"
                " EXISTS(SELECT 1 FROM readiness WHERE job=?2),"
                " EXISTS(SELECT 1 FROM creation_requests WHERE job=?2),"
                " EXISTS(SELECT 1 FROM idempotency WHERE job=?2 AND scope=?3)",
                (
                    bind_digest(job.environment),
                    bind_digest(job.job),
                    _scope(job, ("environment", "create")),
                ),
            ).fetchone()
        return CreationFacts(*map(bool, row))

    def save_readiness(self, job: m.Job, target: bootstrap.Identity) -> None:
        """Insert once, for example after registering the inventory digest."""
        body = identity_codec.encode(target)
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

    def readiness_record(self, job: m.Job) -> tuple[m.Digest, bootstrap.Identity]:
        """Read one bounded record with a matching inventory entry.

        Returns
        -------
        tuple[m.Digest, bootstrap.Identity]
            The inventory digest and verified creation identity.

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
        digest, body = restore_digest(row[0]), row[1]
        if m.Digest.of(body) != digest:
            raise m.LedgerReferenceError
        try:
            return digest, identity_codec.decode(body)
        except ValueError:
            raise m.LedgerReferenceError from None
