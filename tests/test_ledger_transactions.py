"""Exercise the application service against independent SQLite connections."""

import base64
import secrets
import typing as typ
import urllib.parse

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.ledger import append
from khufu.domain import ledger as m
from tests.ledger_worker import run_writer

if typ.TYPE_CHECKING:
    from pathlib import Path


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


def test_canary(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Observe files during WAL activity, including shared memory."""
    secret = b"canary:/" + secrets.token_bytes(24)
    identity = m.Digest(secret)
    with ledger(tmp_path) as db:
        append(db, m.Environment(identity))
        with pytest.raises(m.LedgerError, match="invalid ledger identity") as raised:
            append(db, m.Environment(m.Digest._restore(secret[:-1])))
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
        data += str((
            db.lookup(m.Environment, identity),
            raised.value,
            caplog.text,
        )).encode()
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
            with ledger(tmp_path) as observer:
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
