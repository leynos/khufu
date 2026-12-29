"""Check transactional graph integrity and isolation across connections.

Use application append, competing SQLite writers and an interrupted worker
to detect partial writes, missing constraints and unintended disclosures.
"""

import base64
import secrets
import typing as typ
import urllib.parse

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.application.ledger import append
from khufu.domain import ledger as m
from tests.ledger_worker import run_writer

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.ledger import Ledger


def test_graph(tmp_path: Path) -> None:
    """Prove foreign keys, rollback and cross-connection uniqueness."""
    env, plan, job, step, scope, key, event, digest = map(
        m.Digest.of, (bytes([i]) for i in range(8))
    )
    owner = m.Environment(env)
    operation = m.Idempotency(env, scope, key, job)
    with ledger(tmp_path) as first, ledger(tmp_path) as second:
        with pytest.raises(m.LedgerError, match="transaction failed"):
            append(first, owner, m.Step(step, job))
        assert second.lookup(m.Environment, env) is None, (
            "Transaction partially committed"
        )
        append(
            first,
            owner,
            m.Plan(plan, env),
            m.Job(job, plan, env),
            m.Step(step, job),
            m.Inventory(m.Digest.of(b"resource"), env),
            operation,
            m.Event(event, step, m.EventKind.INTENT),
            m.Artefact(digest, event),
        )
        assert second.lookup(m.Idempotency, env, scope, key) == operation, (
            "Scoped identity lost"
        )
        with pytest.raises(m.LedgerError, match="transaction failed"):
            append(second, operation)
        append(second, m.Idempotency(env, digest, key, job))
        with first.transaction(), pytest.raises(m.LedgerError, match="ledger busy"):
            append(second, owner)


def _canary_graph(db: Ledger, identity: m.Digest) -> tuple[object, ...]:
    """Exercise all eight record shapes with the same hashed input.

    Returns
    -------
    tuple[object, ...]
        The complete graph read back through the typed port.
    """
    records = (
        m.Environment(identity),
        m.Plan(identity, identity),
        m.Job(identity, identity, identity),
        m.Step(identity, identity),
        m.Inventory(identity, identity),
        m.Idempotency(identity, identity, identity, identity),
        m.Event(identity, identity, m.EventKind.INTENT),
        m.Artefact(identity, identity),
    )
    append(db, *records)
    rows = (
        db.lookup(m.Environment, identity),
        db.lookup(m.Plan, identity, identity),
        db.lookup(m.Job, identity),
        db.lookup(m.Step, identity),
        db.lookup(m.Inventory, identity, identity),
        db.lookup(m.Idempotency, identity, identity, identity),
        db.lookup(m.Event, identity),
        db.lookup(m.Artefact, identity, identity),
    )
    if rows != records:
        pytest.fail("Incomplete canary round trip")
    return rows


def test_canary(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Observe files during WAL activity, including shared memory."""
    secret = b"canary:/" + secrets.token_bytes(24)
    identity = m.Digest(secret)
    with ledger(tmp_path) as db:
        rows = _canary_graph(db, identity)
        with pytest.raises(m.LedgerError, match="invalid ledger identity") as raised:
            append(db, m.Environment(restore_digest(secret[:-1])))
        files = list(tmp_path.iterdir())
        assert {file.name for file in files} >= {
            "ledger.db",
            "ledger.db-wal",
            "ledger.db-shm",
        }, "WAL activity missing"
        assert all(file.stat().st_mode & 0o777 == 0o600 for file in files), (
            "Private mode missing"
        )
        data = b"".join(file.read_bytes() for file in files)
        data += str((rows, raised.value, caplog.text)).encode()
        for value in (
            secret,
            base64.b64encode(secret),
            urllib.parse.quote_from_bytes(secret).encode(),
        ):
            assert value not in data, "Canary reached ledger evidence"


def test_interrupted(tmp_path: Path) -> None:
    """Verify a second process observes only the original committed row."""
    owner = m.Environment(m.Digest.of(b"original"))
    with ledger(tmp_path) as db:
        append(db, owner)
    run_writer(tmp_path, crash=True)
    with ledger(tmp_path) as reopened:
        assert reopened.lookup(m.Environment, owner.environment) == owner, (
            "Committed row lost"
        )
        assert reopened.lookup(m.Environment, m.Digest.of(b"partial")) is None, (
            "Partial write survived"
        )


def test_late_observer(tmp_path: Path) -> None:
    """Opening a reader during an existing write must not acquire its lock."""
    owner = m.Environment(m.Digest.of(b"pending"))
    with ledger(tmp_path) as writer:
        with writer.transaction():
            writer.insert(owner)
            with read_ledger(tmp_path) as observer:
                assert observer.lookup(m.Environment, owner.environment) is None, (
                    "Read uncommitted row"
                )
        assert writer.lookup(m.Environment, owner.environment) == owner, (
            "Committed identity missing"
        )


def test_required_transaction(tmp_path: Path) -> None:
    """A refused autocommit cannot publish state or poison a later retry."""
    owner = m.Environment(m.Digest.of(b"owner"))
    root = tmp_path / "new" / "state"
    with ledger(root) as store:
        with pytest.raises(m.LedgerError, match="transaction required"):
            store.insert(owner)
        assert not store.lookup(m.Environment, owner.environment), "Autocommit"
        append(store, owner)
    with ledger(root) as reopened:
        row = reopened.lookup(m.Environment, owner.environment)
        assert row == owner, "Retry did not persist"


def test_competing_key(tmp_path: Path) -> None:
    """A competing submission cannot steal the key after a busy retry."""
    env, plan, first, second, scope, key = map(
        m.Digest.of, (b"owner", b"plan", b"winner", b"loser", b"scope", b"key")
    )
    winner = m.Idempotency(env, scope, key, first)
    loser = m.Idempotency(env, scope, key, second)
    candidate = m.Job(second, plan, env)
    with ledger(tmp_path) as writer, ledger(tmp_path) as rival:
        append(writer, m.Environment(env), m.Plan(plan, env), m.Job(first, plan, env))
        with writer.transaction():
            writer.insert(winner)
            with pytest.raises(m.LedgerError, match="ledger busy"):
                append(rival, candidate, loser)
        with pytest.raises(m.LedgerError, match="transaction failed"):
            append(rival, candidate, loser)
        actual = rival.lookup(m.Idempotency, env, scope, key)
        assert actual == winner, "Key changed owners"
        assert rival.lookup(m.Job, second) is None, "Losing submission persisted"
        append(rival, candidate, m.Idempotency(env, first, key, second))


def test_inventory_scope(tmp_path: Path) -> None:
    """Shared content does not transfer or erase an environment's reference."""
    a, b, resource = map(m.Digest.of, (b"alpha", b"beta", b"shared"))
    left = m.Inventory(resource, a)
    right = m.Inventory(resource, b)
    with ledger(tmp_path) as db:
        append(db, m.Environment(a), m.Environment(b), left)
        with pytest.raises(m.LedgerError, match="invalid environment relation"):
            db.owned(typ.cast("type[m.Plan]", m.Step), a)
        assert not db.owned(m.Inventory, b), "Shared content implied ownership"
        append(db, right)
        with pytest.raises(m.LedgerError, match="transaction failed"):
            append(db, left)
    with ledger(tmp_path) as reader:
        assert reader.lookup(m.Inventory, resource, a) == left, "First owner lost"
        assert reader.owned(m.Inventory, b) == (right,), "Inventory scopes leaked"


def test_caller_error(tmp_path: Path) -> None:
    """The adapter must not reclassify failures from the caller's own block."""
    failure = OSError("caller failure")
    with pytest.raises(OSError, match="caller failure"), ledger(tmp_path):
        raise failure


_OWNER, _OTHER, _PLAN, _JOB, _CHILD = map(
    m.Digest.of, (b"owner", b"other", b"plan", b"job", b"child")
)


@pytest.mark.parametrize(
    "orphan",
    [
        m.Plan(_PLAN, _CHILD),
        m.Job(_CHILD, _PLAN, _OTHER),
        m.Step(_CHILD, _CHILD),
        m.Inventory(_PLAN, _CHILD),
        m.Idempotency(_OTHER, _PLAN, _CHILD, _JOB),
        m.Event(_CHILD, _CHILD, m.EventKind.INTENT),
        m.Artefact(_CHILD, _CHILD),
    ],
)
def test_orphan(tmp_path: Path, orphan: m.Record) -> None:
    """Reject each missing parent, including existing but unrelated owners."""
    with ledger(tmp_path) as store:
        append(
            store,
            m.Environment(_OWNER),
            m.Environment(_OTHER),
            m.Plan(_PLAN, _OWNER),
            m.Job(_JOB, _PLAN, _OWNER),
        )
        with pytest.raises(m.LedgerError, match="transaction failed"):
            append(store, orphan)


def test_caller_sqlite_error(tmp_path: Path) -> None:
    """A caller's SQLite failure rolls back the batch and retains its identity."""
    import sqlite3

    failure = sqlite3.OperationalError("external connection")
    owner = m.Environment(m.Digest.of(b"pending"))
    with ledger(tmp_path) as store:

        def fail_caller() -> None:
            """Abort after a real insert with the caller's own failure."""
            with store.transaction():
                store.insert(owner)
                raise failure

        with pytest.raises(
            sqlite3.OperationalError, match="external connection"
        ) as caught:
            fail_caller()
        assert caught.value is failure, "Replaced caller error"
        assert store.lookup(m.Environment, owner.environment) is None, "Batch leaked"
        append(store, owner)


def test_reserve_before_read(tmp_path: Path) -> None:
    """A competing writer must wait before it can read a stale snapshot."""
    owner = m.Environment(m.Digest.of(b"reserved"))
    with ledger(tmp_path) as writer, ledger(tmp_path) as rival:
        with writer.transaction():
            writer.insert(owner)
            entered = False

            def compete() -> None:
                """Observe whether the rival entered its transaction body."""
                nonlocal entered
                with rival.transaction():
                    entered = True
                    rival.lookup(m.Environment, owner.environment)

            with pytest.raises(m.LedgerError, match=r"^ledger busy$"):
                compete()
            assert not entered, "Read before obtaining the writer reservation"
        with rival.transaction():
            assert rival.lookup(m.Environment, owner.environment) == owner, (
                "Retry did not observe the committed owner"
            )
